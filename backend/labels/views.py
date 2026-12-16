from decimal import Decimal

from django.http import HttpResponse
from rest_framework import generics
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from rest_framework.permissions import IsAuthenticated

from core.mixins import StoreQuerysetMixin
from core.permissions import HasPermission, HasStoreAccess
from labels.defaults import ensure_store_label_defaults
from labels.features import is_label_printing_enabled
from labels.models import LabelPrintSettings, LabelTemplate
from labels.pdf import build_labels_pdf
from labels.serializers import (
    LabelBatchRequestSerializer,
    LabelPrintSettingsSerializer,
    LabelTemplateSerializer,
)
from labels.services import calculate_batch_totals, expand_label_jobs
from labels.sizing import normalize_size


def _require_labels(store):
    store.refresh_from_db(fields=['label_printing_enabled', 'is_active'])
    if not is_label_printing_enabled(store):
        raise PermissionDenied(
            'ميزة طباعة الملصقات غير مفعّلة لهذا المتجر. تواصل مع إدارة المنصة.',
        )


class LabelsFeatureMixin(StoreQuerysetMixin):
    permission_classes = [HasStoreAccess, HasPermission('products', 'products_read')]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        store = self.get_store()
        _require_labels(store)
        ensure_store_label_defaults(store)


class LabelTemplateListCreateView(LabelsFeatureMixin, generics.ListCreateAPIView):
    serializer_class = LabelTemplateSerializer

    def get_permissions(self):
        if self.request.method == 'POST':
            return [IsAuthenticated(), HasStoreAccess(), HasPermission('products')()]
        return super().get_permissions()

    def get_queryset(self):
        return LabelTemplate.objects.filter(store=self.get_store(), is_active=True)

    def perform_create(self, serializer):
        serializer.save(store=self.get_store(), is_system=False)


class LabelTemplateDetailView(LabelsFeatureMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = LabelTemplateSerializer

    def get_permissions(self):
        if self.request.method in ('PUT', 'PATCH', 'DELETE'):
            return [IsAuthenticated(), HasStoreAccess(), HasPermission('products')()]
        return super().get_permissions()

    def get_queryset(self):
        return LabelTemplate.objects.filter(store=self.get_store())

    def perform_destroy(self, instance):
        # Soft-delete system templates; hard-delete custom
        if instance.is_system:
            instance.is_active = False
            instance.save(update_fields=['is_active', 'updated_at'])
        else:
            instance.delete()


class LabelSettingsView(LabelsFeatureMixin, generics.RetrieveUpdateAPIView):
    serializer_class = LabelPrintSettingsSerializer

    def get_permissions(self):
        if self.request.method in ('PUT', 'PATCH'):
            return [IsAuthenticated(), HasStoreAccess(), HasPermission('products')()]
        return super().get_permissions()

    def get_object(self):
        store = self.get_store()
        return ensure_store_label_defaults(store)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['store'] = self.get_store()
        return ctx


class LabelBatchPreviewView(LabelsFeatureMixin, APIView):
    """Expand product×quantity into label payloads for browser print preview."""

    def post(self, request):
        ser = LabelBatchRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        store = self.get_store()
        data = ser.validated_data
        template, width, height, fields = _resolve_layout(store, data)
        jobs = expand_label_jobs(store, data['items'])
        totals = calculate_batch_totals(data['items'])
        settings = ensure_store_label_defaults(store)
        return Response({
            'totals': totals,
            'template': LabelTemplateSerializer(template).data if template else None,
            'width_mm': str(width),
            'height_mm': str(height),
            'fields': fields,
            'dpi': settings.dpi,
            'media_type': settings.media_type,
            'orientation': settings.orientation,
            'rotate_deg': int(data.get('rotate_deg') if data.get('rotate_deg') is not None else settings.rotate_deg),
            'printer_profile': settings.printer_profile,
            'margin_mm': str(settings.margin_mm),
            'offset_x_mm': str(settings.offset_x_mm),
            'offset_y_mm': str(settings.offset_y_mm),
            'labels': jobs,
            'print_notes': (
                [
                    'وضع طابعة فواتير + رول لصاقات: الصفحة = ملصق واحد 40×30 مم مع تدوير 90°.',
                    'مهم جداً: في درايفر الطابعة غيّر مؤقتاً من Receipt/Continuous إلى Gap أو Label.',
                    'حجم الورق بالدرايفر = 40×30 مم (ملصق واحد)، مقياس 100%، عطّل Fit-to-page.',
                    'إذا المحتوى مقلوب: زر تدوير 270° أو 0°. إذا مقطوع: زر تبديل العرض↔الارتفاع.',
                    'يُفضَّل تصدير PDF ثم الطباعة — أوضح من طباعة المتصفح على طابعات الفواتير.',
                ]
                if settings.printer_profile == 'receipt_hybrid'
                else [
                    'الدرايفر: Gap/Label، حجم ملصق واحد، عطّل Fit-to-page، مقياس 100%.',
                    'إن طلع المحتوى مقلوب جرّب تدوير 0° / 90° / 270°.',
                    'إعدادات التطبيق لا تستبدل تعريف الطابعة.',
                ]
            ),
        })


class LabelBatchPdfView(LabelsFeatureMixin, APIView):
    permission_classes = [HasStoreAccess, HasPermission('products', 'products_read')]

    def post(self, request):
        ser = LabelBatchRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        store = self.get_store()
        data = ser.validated_data
        _template, width, height, fields = _resolve_layout(store, data)
        jobs = expand_label_jobs(store, data['items'])
        if not jobs:
            raise ValidationError({'items': 'لا توجد ملصقات للتصدير (تحقق من الباركود والكميات).'})
        settings = ensure_store_label_defaults(store)
        rotate = data.get('rotate_deg')
        if rotate is None:
            rotate = settings.rotate_deg
        pdf_bytes = build_labels_pdf(
            jobs,
            width_mm=width,
            height_mm=height,
            fields=fields,
            margin_mm=settings.margin_mm,
            offset_x_mm=settings.offset_x_mm,
            offset_y_mm=settings.offset_y_mm,
            rotate_deg=int(rotate or 0),
        )
        resp = HttpResponse(pdf_bytes, content_type='application/pdf')
        resp['Content-Disposition'] = 'attachment; filename="mobishop-labels.pdf"'
        return resp


class LabelTestPrintView(LabelsFeatureMixin, APIView):
    """Return a single sample label payload using current settings (no fake silent print)."""

    def post(self, request):
        store = self.get_store()
        settings = ensure_store_label_defaults(store)
        template = settings.default_template
        fields = list(template.fields) if template else ['name', 'barcode', 'barcode_text', 'price']
        if not settings.show_price_by_default:
            fields = [f for f in fields if f != 'price']
        width, height = normalize_size(settings.width_mm, settings.height_mm)
        sample = {
            'product_id': 0,
            'name': 'ملصق تجريبي',
            'model': 'TEST',
            'sku': 'TEST-SKU',
            'imei': '',
            'price': '99.00',
            'currency': store.currency,
            'barcode': f'{store.id:04d}0000000001',
            'barcode_text': f'{store.id:04d}0000000001',
            'symbology': 'CODE128',
            'jsbarcode_format': 'CODE128',
            'has_barcode': True,
        }
        return Response({
            'width_mm': str(width),
            'height_mm': str(height),
            'fields': fields,
            'margin_mm': str(settings.margin_mm),
            'offset_x_mm': str(settings.offset_x_mm),
            'offset_y_mm': str(settings.offset_y_mm),
            'dpi': settings.dpi,
            'media_type': settings.media_type,
            'labels': [sample],
            'print_notes': [
                'ملصق اختبار لرول Gap المقصوص — اطبعه PDF أو من المتصفح بحجم ملصق واحد.',
                'بالدرايفر: Gap/Label + مقاس الورق = أبعاد الملصق، مقياس 100%.',
                'تحقق من المسح بعد الطباعة على 203 DPI.',
            ],
        })


def _resolve_layout(store, data):
    settings = ensure_store_label_defaults(store)
    template = None
    tid = data.get('template_id')
    if tid:
        template = LabelTemplate.objects.filter(store=store, pk=tid, is_active=True).first()
        if not template:
            raise ValidationError({'template_id': 'القالب غير موجود.'})
    elif settings.default_template_id:
        template = settings.default_template

    width = data.get('width_mm') or (template.width_mm if template else settings.width_mm)
    height = data.get('height_mm') or (template.height_mm if template else settings.height_mm)
    width, height = normalize_size(width, height)
    explicit_fields = data.get('fields')
    if explicit_fields is not None:
        fields = list(explicit_fields)
    else:
        fields = list(template.fields) if template else ['name', 'barcode', 'barcode_text', 'price']
        show_price = data.get('show_price')
        if show_price is None:
            show_price = settings.show_price_by_default
        if not show_price:
            fields = [f for f in fields if f != 'price']
    fields = [f for f in fields if f in {
        'name', 'model', 'price', 'barcode', 'barcode_text', 'imei', 'sku',
    }]
    if not fields:
        fields = ['name', 'barcode', 'barcode_text']
    return template, Decimal(width), Decimal(height), fields
