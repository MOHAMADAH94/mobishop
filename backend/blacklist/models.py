from django.conf import settings
from django.db import models


class BlacklistedDevice(models.Model):
    """
    Shared suspicious/stolen device registry across all stores.
    Only phone model + primary IMEI are stored (Apple-like check service).
    """

    imei = models.CharField(max_length=20, unique=True, db_index=True)
    phone_model = models.CharField(max_length=120, verbose_name='نوع الجوال')
    store = models.ForeignKey(
        'stores.Store',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='blacklist_reports',
    )
    reported_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='blacklist_reports',
    )
    # لقطة نصية مستقلة: تبقى مقروءة حتى بعد حذف المتجر أو المستخدم.
    store_name = models.CharField(max_length=200, blank=True)
    reporter_username = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'جهاز في القائمة السوداء'
        verbose_name_plural = 'القائمة السوداء'

    def __str__(self):
        return f'{self.phone_model} — {self.imei}'
