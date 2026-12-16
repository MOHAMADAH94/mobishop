from django.db import models


class LabelTemplate(models.Model):
    """Reusable thermal label layout for a store (or system seed copied per store)."""

    class Kind(models.TextChoices):
        SMALL = 'small', 'ملصق صغير'
        STANDARD = 'standard', 'ملصق منتج قياسي'
        DEVICE = 'device', 'ملصق جهاز'
        PRICE = 'price', 'ملصق سعر'
        CUSTOM = 'custom', 'مخصص'

    store = models.ForeignKey(
        'stores.Store',
        on_delete=models.CASCADE,
        related_name='label_templates',
    )
    name = models.CharField(max_length=120)
    kind = models.CharField(max_length=20, choices=Kind.choices, default=Kind.STANDARD)
    width_mm = models.DecimalField(max_digits=6, decimal_places=2)
    height_mm = models.DecimalField(max_digits=6, decimal_places=2)
    # Supported field keys: name, model, price, barcode, barcode_text, imei, sku
    fields = models.JSONField(default=list)
    is_system = models.BooleanField(
        default=False,
        help_text='قالب افتراضي أُنشئ للنظام — يمكن تعديله لكل متجر',
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['kind', 'name']
        indexes = [
            models.Index(fields=['store', 'is_active']),
        ]

    def __str__(self):
        return f'{self.name} ({self.width_mm}×{self.height_mm}mm)'


class LabelPrintSettings(models.Model):
    """Per-store label printer preferences (application-level, not driver settings)."""

    class Dpi(models.IntegerChoices):
        DPI_203 = 203, '203 DPI'
        DPI_300 = 300, '300 DPI'

    class MediaType(models.TextChoices):
        GAP = 'gap', 'Gap'
        BLACK_MARK = 'black_mark', 'Black Mark'
        CONTINUOUS = 'continuous', 'Continuous'

    class Orientation(models.TextChoices):
        PORTRAIT = 'portrait', 'عمودي'
        LANDSCAPE = 'landscape', 'أفقي'

    class PrinterProfile(models.TextChoices):
        STANDARD = 'standard', 'طابعة ملصقات مخصصة'
        RECEIPT_HYBRID = 'receipt_hybrid', 'طابعة فواتير + رول لصاقات'

    store = models.OneToOneField(
        'stores.Store',
        on_delete=models.CASCADE,
        related_name='label_print_settings',
    )
    default_template = models.ForeignKey(
        LabelTemplate,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+',
    )
    width_mm = models.DecimalField(max_digits=6, decimal_places=2, default=40)
    height_mm = models.DecimalField(max_digits=6, decimal_places=2, default=30)
    dpi = models.PositiveSmallIntegerField(choices=Dpi.choices, default=Dpi.DPI_203)
    media_type = models.CharField(
        max_length=20,
        choices=MediaType.choices,
        default=MediaType.GAP,
    )
    orientation = models.CharField(
        max_length=20,
        choices=Orientation.choices,
        default=Orientation.LANDSCAPE,
        help_text='اختياري للعميل — لا يغيّر المقاس تلقائياً',
    )
    margin_mm = models.DecimalField(max_digits=5, decimal_places=2, default=1)
    offset_x_mm = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    offset_y_mm = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    show_price_by_default = models.BooleanField(default=True)
    rotate_deg = models.PositiveSmallIntegerField(
        default=90,
        choices=[(0, '0°'), (90, '90°'), (270, '270°')],
        help_text='تدوير محتوى الطباعة/PDF للطابعات الحرارية ورول Gap (Xprinter)',
    )
    printer_profile = models.CharField(
        max_length=20,
        choices=PrinterProfile.choices,
        default=PrinterProfile.RECEIPT_HYBRID,
        help_text='طابعة فواتير تقبل رول لصاقات صغير تحتاج ترتيب خاص (40×30 + Gap + تدوير)',
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'إعدادات طباعة الملصقات'
        verbose_name_plural = 'إعدادات طباعة الملصقات'

    def __str__(self):
        return f'إعدادات ملصقات — {self.store.name}'
