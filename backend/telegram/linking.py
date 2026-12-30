import hashlib
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from stores.models import StoreMembership
from telegram.models import TelegramConnection, TelegramLinkToken

TOKEN_TTL = timedelta(minutes=5)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode('utf-8')).hexdigest()


def issue_link_token(user, store):
    """Create a single-use token. The raw value is returned once and never stored."""
    raw = secrets.token_urlsafe(24)
    now = timezone.now()
    TelegramLinkToken.objects.filter(user=user, store=store, used_at__isnull=True).update(used_at=now)
    TelegramLinkToken.objects.create(
        user=user,
        store=store,
        token_hash=hash_token(raw),
        expires_at=now + TOKEN_TTL,
    )
    return raw, now + TOKEN_TTL


def cancel_pending_tokens(user, store):
    TelegramLinkToken.objects.filter(user=user, store=store, used_at__isnull=True).update(
        used_at=timezone.now(),
    )


def connection_for(user, store):
    return TelegramConnection.objects.filter(user=user, store=store).first()


def disconnect_connection(user, store):
    now = timezone.now()
    cancel_pending_tokens(user, store)
    connection = connection_for(user, store)
    if connection is None:
        return None
    connection.status = TelegramConnection.Status.DISCONNECTED
    connection.disconnected_at = now
    connection.chat_id = ''
    connection.telegram_username = ''
    connection.save(update_fields=[
        'status', 'disconnected_at', 'chat_id', 'telegram_username',
    ])
    return connection


@transaction.atomic
def consume_link_token(raw_token, chat_id, telegram_username=''):
    """Validate a deep-link token and bind this chat to the token's user and store."""
    if not raw_token or not chat_id:
        return None, 'رمز الربط غير صالح.'

    token = (
        TelegramLinkToken.objects.select_for_update()
        .select_related('user', 'store')
        .filter(token_hash=hash_token(str(raw_token).strip()))
        .first()
    )
    if token is None:
        return None, 'رمز الربط غير صالح أو مستخدم مسبقاً.'
    if token.used_at is not None:
        return None, 'رمز الربط مستخدم مسبقاً.'
    if token.expires_at <= timezone.now():
        token.used_at = timezone.now()
        token.save(update_fields=['used_at'])
        return None, 'انتهت صلاحية رمز الربط. أنشئ رمزاً جديداً من موبي شوب.'

    membership = StoreMembership.objects.filter(
        store=token.store,
        user=token.user,
        is_active=True,
    ).exists()
    if not membership or not token.store.is_active or not token.store.telegram_enabled:
        token.used_at = timezone.now()
        token.save(update_fields=['used_at'])
        return None, 'لا يمكن ربط هذا الحساب بهذا المتجر.'

    chat_id = str(chat_id)
    taken = (
        TelegramConnection.objects.select_for_update()
        .filter(
            store=token.store,
            chat_id=chat_id,
            status=TelegramConnection.Status.ACTIVE,
        )
        .exclude(user=token.user)
        .exists()
    )
    if taken:
        return None, 'حساب تيليغرام هذا مرتبط مسبقاً بمستخدم آخر في هذا المتجر.'

    now = timezone.now()
    connection, _created = TelegramConnection.objects.select_for_update().get_or_create(
        user=token.user,
        store=token.store,
        defaults={'status': TelegramConnection.Status.DISCONNECTED},
    )
    connection.chat_id = chat_id
    connection.telegram_username = (telegram_username or '')[:64]
    connection.status = TelegramConnection.Status.ACTIVE
    connection.linked_at = now
    connection.last_interaction_at = now
    connection.disconnected_at = None
    connection.save()

    token.used_at = now
    token.save(update_fields=['used_at'])
    TelegramLinkToken.objects.filter(
        user=token.user, store=token.store, used_at__isnull=True,
    ).update(used_at=now)
    return connection, None
