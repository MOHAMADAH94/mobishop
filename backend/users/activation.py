import secrets
from datetime import timedelta

from django.utils import timezone

from users.models import AccountActivation

ACTIVATION_HOURS = 48


def issue_activation(user) -> AccountActivation:
    """Invalidate previous unused links and issue a fresh one."""
    AccountActivation.objects.filter(user=user, used_at__isnull=True).update(used_at=timezone.now())
    return AccountActivation.objects.create(
        user=user,
        token=secrets.token_urlsafe(32),
        expires_at=timezone.now() + timedelta(hours=ACTIVATION_HOURS),
    )


def get_valid_activation(token: str):
    if not token:
        return None
    activation = AccountActivation.objects.select_related('user').filter(token=token).first()
    if not activation or activation.used_at or activation.expires_at <= timezone.now():
        return None
    if activation.user.has_usable_password():
        return None
    if not activation.user.is_active:
        return None
    from stores.models import Store, StoreMembership
    memberships = StoreMembership.objects.filter(user=activation.user)
    if memberships.exists() and not memberships.filter(is_active=True).exists() and not Store.objects.filter(owner=activation.user).exists():
        return None
    return activation
