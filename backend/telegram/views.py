import hmac

from django.conf import settings
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import HasStoreAccess
from core.role_permissions import get_effective_permissions
from core.store_context import ensure_store_context
from telegram.bot import handle_update
from telegram.client import TelegramAPIError, bot_configured, send_message
from telegram.linking import (
    cancel_pending_tokens,
    connection_for,
    disconnect_connection,
    issue_link_token,
)
from telegram.models import (
    TelegramConnection,
    TelegramLinkToken,
    TelegramNotificationPreference,
)
from telegram.notifications import KIND_LABELS, KIND_PERMISSIONS, preference_enabled


def _require_store(request):
    store = ensure_store_context(request)
    if store is None:
        return None, Response({'detail': 'يجب اختيار متجر.'}, status=status.HTTP_403_FORBIDDEN)
    return store, None


def _require_telegram_enabled(store):
    if not store.telegram_enabled:
        return Response(
            {'detail': 'تكامل تيليغرام غير مفعّل لهذا المتجر.'},
            status=status.HTTP_403_FORBIDDEN,
        )
    return None


def _allowed_kinds(request, store):
    role = getattr(request, 'store_role', None)
    if role is None:
        return []
    perms = get_effective_permissions(store, role)
    kinds = []
    for kind, label in KIND_LABELS.items():
        needed = KIND_PERMISSIONS.get(kind, ())
        if '*' in perms or any(code in perms for code in needed):
            kinds.append({'kind': kind, 'label': label})
    return kinds


def _status_payload(request, store):
    connection = connection_for(request.user, store)
    pending = TelegramLinkToken.objects.filter(
        user=request.user,
        store=store,
        used_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).exists()
    connected = bool(
        connection
        and connection.status == TelegramConnection.Status.ACTIVE
        and connection.chat_id
    )
    state = 'connected' if connected else ('pending' if pending else 'disconnected')
    preferences = []
    for item in _allowed_kinds(request, store):
        preferences.append({
            'kind': item['kind'],
            'label': item['label'],
            'enabled': preference_enabled(request.user, store, item['kind']) if connected else False,
        })
    return {
        'configured': bot_configured(),
        'bot_username': getattr(settings, 'TELEGRAM_BOT_USERNAME', '') if bot_configured() else '',
        'state': state,
        'store_name': store.name,
        'telegram_username': connection.telegram_username if connected else '',
        'linked_at': connection.linked_at if connected else None,
        'preferences': preferences,
        'store_enabled': bool(store.telegram_enabled),
    }


class TelegramStatusView(APIView):
    permission_classes = [IsAuthenticated, HasStoreAccess]

    def get(self, request):
        store, error = _require_store(request)
        if error:
            return error
        return Response(_status_payload(request, store))


class TelegramLinkView(APIView):
    permission_classes = [IsAuthenticated, HasStoreAccess]

    def post(self, request):
        store, error = _require_store(request)
        if error:
            return error
        disabled = _require_telegram_enabled(store)
        if disabled:
            return disabled
        if not bot_configured():
            return Response(
                {'detail': 'ربط تيليغرام غير متاح حالياً.'},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        raw, expires_at = issue_link_token(request.user, store)
        username = settings.TELEGRAM_BOT_USERNAME.lstrip('@')
        return Response({
            'deep_link': f'https://t.me/{username}?start={raw}',
            'expires_at': expires_at,
            'expires_in_seconds': 300,
        })

    def delete(self, request):
        store, error = _require_store(request)
        if error:
            return error
        cancel_pending_tokens(request.user, store)
        return Response(_status_payload(request, store))


class TelegramDisconnectView(APIView):
    permission_classes = [IsAuthenticated, HasStoreAccess]

    def post(self, request):
        store, error = _require_store(request)
        if error:
            return error
        disconnect_connection(request.user, store)
        return Response(_status_payload(request, store))


class TelegramPreferencesView(APIView):
    permission_classes = [IsAuthenticated, HasStoreAccess]

    def get(self, request):
        store, error = _require_store(request)
        if error:
            return error
        return Response({'preferences': _status_payload(request, store)['preferences']})

    def put(self, request):
        store, error = _require_store(request)
        if error:
            return error
        disabled = _require_telegram_enabled(store)
        if disabled:
            return disabled
        connection = connection_for(request.user, store)
        if not connection or connection.status != TelegramConnection.Status.ACTIVE:
            return Response(
                {'detail': 'اربط تيليغرام أولاً قبل تعديل الإشعارات.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        incoming = request.data.get('preferences')
        if not isinstance(incoming, list):
            return Response({'detail': 'صيغة التفضيلات غير صحيحة.'}, status=status.HTTP_400_BAD_REQUEST)
        allowed = {item['kind'] for item in _allowed_kinds(request, store)}
        for row in incoming:
            if not isinstance(row, dict):
                return Response({'detail': 'صيغة التفضيلات غير صحيحة.'}, status=status.HTTP_400_BAD_REQUEST)
            kind = row.get('kind')
            if kind not in allowed:
                return Response({'detail': 'نوع إشعار غير مسموح.'}, status=status.HTTP_400_BAD_REQUEST)
            TelegramNotificationPreference.objects.update_or_create(
                user=request.user,
                store=store,
                kind=kind,
                defaults={'enabled': bool(row.get('enabled'))},
            )
        return Response({'preferences': _status_payload(request, store)['preferences']})


class TelegramTestView(APIView):
    permission_classes = [IsAuthenticated, HasStoreAccess]

    def post(self, request):
        store, error = _require_store(request)
        if error:
            return error
        disabled = _require_telegram_enabled(store)
        if disabled:
            return disabled
        connection = connection_for(request.user, store)
        if not connection or connection.status != TelegramConnection.Status.ACTIVE or not connection.chat_id:
            return Response({'detail': 'لا يوجد ربط نشط.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            send_message(
                connection.chat_id,
                f'رسالة تجريبية من موبي شوب.\nالمتجر: {store.name}',
            )
        except TelegramAPIError:
            return Response(
                {'detail': 'تعذر إرسال الرسالة التجريبية.'},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        connection.last_interaction_at = timezone.now()
        connection.save(update_fields=['last_interaction_at'])
        return Response({'detail': 'تم إرسال رسالة تجريبية.'})


class TelegramWebhookView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        expected = getattr(settings, 'TELEGRAM_WEBHOOK_SECRET', '') or ''
        provided = request.headers.get('X-Telegram-Bot-Api-Secret-Token', '')
        provided = str(provided)
        expected = str(expected)
        if (
            not expected
            or len(provided) != len(expected)
            or not hmac.compare_digest(provided, expected)
        ):
            return Response({'detail': 'غير مصرح.'}, status=status.HTTP_403_FORBIDDEN)
        handle_update(request.data if isinstance(request.data, dict) else {})
        return Response({'ok': True})
