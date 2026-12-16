"""Default thermal label sizes and templates (seeded per store)."""
from decimal import Decimal

from labels.models import LabelTemplate

# Common international thermal label sizes (W×H mm) + optional portrait rolls
SIZE_PRESETS = [
    {'width_mm': Decimal('40'), 'height_mm': Decimal('25'), 'label': '40 × 25 mm'},
    {'width_mm': Decimal('40'), 'height_mm': Decimal('30'), 'label': '40 × 30 mm'},
    {'width_mm': Decimal('50'), 'height_mm': Decimal('25'), 'label': '50 × 25 mm'},
    {'width_mm': Decimal('50'), 'height_mm': Decimal('30'), 'label': '50 × 30 mm'},
    {'width_mm': Decimal('50'), 'height_mm': Decimal('40'), 'label': '50 × 40 mm'},
    {'width_mm': Decimal('60'), 'height_mm': Decimal('40'), 'label': '60 × 40 mm'},
    {'width_mm': Decimal('70'), 'height_mm': Decimal('50'), 'label': '70 × 50 mm'},
    {'width_mm': Decimal('80'), 'height_mm': Decimal('50'), 'label': '80 × 50 mm'},
    {'width_mm': Decimal('80'), 'height_mm': Decimal('60'), 'label': '80 × 60 mm'},
    {'width_mm': Decimal('100'), 'height_mm': Decimal('50'), 'label': '100 × 50 mm'},
    {'width_mm': Decimal('100'), 'height_mm': Decimal('70'), 'label': '100 × 70 mm'},
    {'width_mm': Decimal('100'), 'height_mm': Decimal('150'), 'label': '100 × 150 mm'},
    {'width_mm': Decimal('30'), 'height_mm': Decimal('40'), 'label': '30 × 40 mm (عمودي اختياري)'},
    {'width_mm': Decimal('40'), 'height_mm': Decimal('50'), 'label': '40 × 50 mm (عمودي اختياري)'},
    {'width_mm': Decimal('40'), 'height_mm': Decimal('60'), 'label': '40 × 60 mm (عمودي اختياري)'},
]

# Field keys allowed on templates
ALLOWED_FIELDS = frozenset({
    'name', 'model', 'price', 'barcode', 'barcode_text', 'imei', 'sku',
})

DEFAULT_TEMPLATES = [
    {
        'name': 'ملصق عمودي 30×40',
        'kind': LabelTemplate.Kind.CUSTOM,
        'width_mm': Decimal('30'),
        'height_mm': Decimal('40'),
        'fields': ['name', 'model', 'price', 'barcode', 'barcode_text'],
    },
    {
        'name': 'ملصق عمودي 40×60',
        'kind': LabelTemplate.Kind.CUSTOM,
        'width_mm': Decimal('40'),
        'height_mm': Decimal('60'),
        'fields': ['name', 'price', 'barcode', 'barcode_text'],
    },
    {
        'name': 'ملصق جهاز عمودي',
        'kind': LabelTemplate.Kind.CUSTOM,
        'width_mm': Decimal('30'),
        'height_mm': Decimal('40'),
        'fields': ['name', 'imei', 'barcode', 'barcode_text'],
    },
    {
        'name': 'ملصق صغير',
        'kind': LabelTemplate.Kind.SMALL,
        'width_mm': Decimal('40'),
        'height_mm': Decimal('25'),
        'fields': ['name', 'barcode', 'barcode_text'],
    },
    {
        'name': 'ملصق منتج قياسي',
        'kind': LabelTemplate.Kind.STANDARD,
        'width_mm': Decimal('50'),
        'height_mm': Decimal('30'),
        'fields': ['name', 'model', 'price', 'barcode', 'barcode_text'],
    },
    {
        'name': 'ملصق جهاز',
        'kind': LabelTemplate.Kind.DEVICE,
        'width_mm': Decimal('50'),
        'height_mm': Decimal('30'),
        'fields': ['name', 'imei', 'barcode', 'barcode_text'],
    },
    {
        'name': 'ملصق سعر',
        'kind': LabelTemplate.Kind.PRICE,
        'width_mm': Decimal('60'),
        'height_mm': Decimal('40'),
        'fields': ['name', 'price', 'barcode', 'barcode_text'],
    },
]


def _ensure_default_template(store, spec):
    """Idempotent seed for one system template; collapses accidental duplicates."""
    matches = list(
        LabelTemplate.objects.filter(
            store=store,
            kind=spec['kind'],
            name=spec['name'],
        ).order_by('id')
    )
    if matches:
        keeper = matches[0]
        extras = matches[1:]
        if extras:
            from labels.models import LabelPrintSettings
            extra_ids = [t.id for t in extras]
            LabelPrintSettings.objects.filter(
                store=store, default_template_id__in=extra_ids,
            ).update(default_template=keeper)
            LabelTemplate.objects.filter(id__in=extra_ids).delete()
        return keeper

    return LabelTemplate.objects.create(
        store=store,
        kind=spec['kind'],
        name=spec['name'],
        width_mm=spec['width_mm'],
        height_mm=spec['height_mm'],
        fields=list(spec['fields']),
        is_system=True,
        is_active=True,
    )


def ensure_store_label_defaults(store):
    """Create default templates + settings if missing (idempotent)."""
    from labels.models import LabelPrintSettings

    for spec in DEFAULT_TEMPLATES:
        _ensure_default_template(store, spec)

    settings, created = LabelPrintSettings.objects.get_or_create(
        store=store,
        defaults={
            'width_mm': Decimal('40'),
            'height_mm': Decimal('30'),
            'orientation': 'landscape',
            'rotate_deg': 90,
            'media_type': 'gap',
            'printer_profile': 'receipt_hybrid',
            'margin_mm': Decimal('1.2'),
            'dpi': 203,
        },
    )
    if created or not settings.default_template_id:
        default = (
            LabelTemplate.objects.filter(
                store=store, kind=LabelTemplate.Kind.STANDARD, is_active=True,
            ).first()
            or LabelTemplate.objects.filter(store=store, is_active=True).first()
        )
        if default and settings.default_template_id != default.id:
            settings.default_template = default
            # Keep receipt-hybrid sticker size; don't inherit landscape template dims
            if getattr(settings, 'printer_profile', '') != 'receipt_hybrid':
                settings.width_mm = default.width_mm
                settings.height_mm = default.height_mm
                settings.save(update_fields=[
                    'default_template', 'width_mm', 'height_mm', 'updated_at',
                ])
            else:
                settings.save(update_fields=['default_template', 'updated_at'])
    return settings
