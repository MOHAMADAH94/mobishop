from django.conf import settings
from django.db import models


class TelegramConnection(models.Model):
    class Status(models.TextChoices):
        ACTIVE = 'active', 'مرتبط'
        DISCONNECTED = 'disconnected', 'غير مرتبط'
        BLOCKED = 'blocked', 'محظور'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='telegram_connections',
        db_constraint=False,
    )
    store = models.ForeignKey(
        'stores.Store',
        on_delete=models.CASCADE,
        related_name='telegram_connections',
        db_constraint=False,
    )
    chat_id = models.CharField(max_length=32, blank=True, default='')
    telegram_username = models.CharField(max_length=64, blank=True, default='')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DISCONNECTED)
    created_at = models.DateTimeField(auto_now_add=True)
    linked_at = models.DateTimeField(null=True, blank=True)
    last_interaction_at = models.DateTimeField(null=True, blank=True)
    disconnected_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('user', 'store')
        indexes = [
            models.Index(fields=['store', 'status']),
            models.Index(fields=['chat_id', 'status']),
        ]

    def __str__(self):
        return f'{self.user_id} @ {self.store_id} ({self.status})'


class TelegramLinkToken(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='telegram_link_tokens',
        db_constraint=False,
    )
    store = models.ForeignKey(
        'stores.Store',
        on_delete=models.CASCADE,
        related_name='telegram_link_tokens',
        db_constraint=False,
    )
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['user', 'store', 'used_at']),
        ]


class TelegramNotificationPreference(models.Model):
    class Kind(models.TextChoices):
        LOW_STOCK = 'low_stock', 'تنبيه المخزون المنخفض'
        SALE = 'sale', 'فاتورة بيع جديدة'
        PURCHASE = 'purchase', 'فاتورة شراء جديدة'
        REPAIR = 'repair', 'سجل صيانة جديد'
        SUBSCRIPTION = 'subscription', 'تذكير انتهاء الاشتراك'
        DAILY_SUMMARY = 'daily_summary', 'ملخص المبيعات اليومي'
        RECEIVABLE = 'receivable', 'تنبيه دين عميل'
        SALE_PAYMENT = 'sale_payment', 'دفعة على فاتورة بيع'
        SALE_RETURN = 'sale_return', 'مرتجع بيع'
        SALE_CANCEL = 'sale_cancel', 'إلغاء فاتورة بيع'
        PURCHASE_PAYMENT = 'purchase_payment', 'دفعة على فاتورة شراء'
        PURCHASE_CANCEL = 'purchase_cancel', 'إلغاء فاتورة شراء'
        REPAIR_UPDATE = 'repair_update', 'تحديث حالة صيانة'
        REPAIR_PAYMENT = 'repair_payment', 'دفعة صيانة'
        EXPENSE = 'expense', 'مصروف جديد'

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='telegram_notification_preferences',
        db_constraint=False,
    )
    store = models.ForeignKey(
        'stores.Store',
        on_delete=models.CASCADE,
        related_name='telegram_notification_preferences',
        db_constraint=False,
    )
    kind = models.CharField(max_length=32, choices=Kind.choices)
    enabled = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('user', 'store', 'kind')


class TelegramNotificationLog(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'قيد الإرسال'
        SENT = 'sent', 'تم الإرسال'
        FAILED = 'failed', 'فشل مؤقت'
        SKIPPED = 'skipped', 'تم التجاوز'
        PERMANENT = 'permanent', 'فشل دائم'

    connection = models.ForeignKey(
        TelegramConnection,
        on_delete=models.CASCADE,
        related_name='notification_logs',
    )
    store = models.ForeignKey(
        'stores.Store',
        on_delete=models.CASCADE,
        related_name='telegram_notification_logs',
        db_constraint=False,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='telegram_notification_logs',
        db_constraint=False,
    )
    kind = models.CharField(max_length=32)
    event_key = models.CharField(max_length=120)
    message_text = models.TextField(blank=True, default='')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    telegram_message_id = models.CharField(max_length=32, blank=True, default='')
    error_message = models.CharField(max_length=300, blank=True, default='')
    attempts = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    delivered_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('connection', 'event_key')
        indexes = [
            models.Index(fields=['status', 'created_at']),
            models.Index(fields=['store', 'kind']),
        ]
