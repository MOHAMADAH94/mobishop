from decimal import Decimal

from rest_framework import serializers

from labels.defaults import ALLOWED_FIELDS, SIZE_PRESETS
from labels.models import LabelPrintSettings, LabelTemplate


class LabelTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = LabelTemplate
        fields = (
            'id', 'name', 'kind', 'width_mm', 'height_mm', 'fields',
            'is_system', 'is_active', 'created_at', 'updated_at',
        )
        read_only_fields = ('id', 'is_system', 'created_at', 'updated_at')

    def validate_width_mm(self, value):
        if value < Decimal('10') or value > Decimal('200'):
            raise serializers.ValidationError('عرض الملصق يجب أن يكون بين 10 و 200 مم.')
        return value

    def validate_height_mm(self, value):
        if value < Decimal('10') or value > Decimal('200'):
            raise serializers.ValidationError('ارتفاع الملصق يجب أن يكون بين 10 و 200 مم.')
        return value

    def validate_fields(self, value):
        if not isinstance(value, list) or not value:
            raise serializers.ValidationError('اختر حقلاً واحداً على الأقل.')
        cleaned = []
        for item in value:
            key = str(item).strip()
            if key not in ALLOWED_FIELDS:
                raise serializers.ValidationError(f'حقل غير مدعوم: {key}')
            if key not in cleaned:
                cleaned.append(key)
        if 'barcode' not in cleaned and 'barcode_text' not in cleaned:
            # labels without any barcode still allowed for price-only, but warn via requiring name
            pass
        if 'name' not in cleaned and 'price' not in cleaned and 'barcode' not in cleaned:
            raise serializers.ValidationError('القالب يحتاج على الأقل اسماً أو سعراً أو باركوداً.')
        return cleaned


class LabelPrintSettingsSerializer(serializers.ModelSerializer):
    size_presets = serializers.SerializerMethodField()
    feature_enabled = serializers.SerializerMethodField()

    class Meta:
        model = LabelPrintSettings
        fields = (
            'default_template', 'width_mm', 'height_mm', 'dpi', 'media_type',
            'orientation', 'margin_mm', 'offset_x_mm', 'offset_y_mm',
            'show_price_by_default', 'rotate_deg', 'printer_profile',
            'updated_at', 'size_presets', 'feature_enabled',
        )
        read_only_fields = ('updated_at', 'size_presets', 'feature_enabled')

    def validate_rotate_deg(self, value):
        if value not in (0, 90, 270):
            raise serializers.ValidationError('زاوية التدوير يجب أن تكون 0 أو 90 أو 270.')
        return value

    def update(self, instance, validated_data):
        switching_to_hybrid = (
            validated_data.get('printer_profile') == 'receipt_hybrid'
            and instance.printer_profile != 'receipt_hybrid'
        )
        instance = super().update(instance, validated_data)
        if switching_to_hybrid:
            instance.width_mm = validated_data.get('width_mm', 40)
            instance.height_mm = validated_data.get('height_mm', 30)
            instance.media_type = 'gap'
            instance.orientation = 'landscape'
            instance.rotate_deg = validated_data.get('rotate_deg', 90)
            instance.dpi = 203
            instance.margin_mm = validated_data.get('margin_mm', 1.2)
            instance.save(update_fields=[
                'width_mm', 'height_mm', 'media_type', 'orientation',
                'rotate_deg', 'dpi', 'margin_mm', 'updated_at',
            ])
        return instance

    def get_size_presets(self, _obj):
        return [
            {
                'width_mm': str(p['width_mm']),
                'height_mm': str(p['height_mm']),
                'label': p['label'],
            }
            for p in SIZE_PRESETS
        ]

    def get_feature_enabled(self, obj):
        from labels.features import is_label_printing_enabled
        return is_label_printing_enabled(obj.store)

    def validate_default_template(self, value):
        store = self.context.get('store')
        if value and store and value.store_id != store.id:
            raise serializers.ValidationError('القالب لا يتبع هذا المتجر.')
        return value


class LabelBatchItemSerializer(serializers.Serializer):
    product_id = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=99)


class LabelBatchRequestSerializer(serializers.Serializer):
    items = LabelBatchItemSerializer(many=True)
    template_id = serializers.IntegerField(required=False, allow_null=True)
    width_mm = serializers.DecimalField(
        max_digits=6, decimal_places=2, required=False, allow_null=True,
    )
    height_mm = serializers.DecimalField(
        max_digits=6, decimal_places=2, required=False, allow_null=True,
    )
    fields = serializers.ListField(
        child=serializers.CharField(), required=False, allow_null=True,
    )
    show_price = serializers.BooleanField(required=False, allow_null=True)
    rotate_deg = serializers.IntegerField(required=False, allow_null=True)

    def validate_items(self, value):
        if not value:
            raise serializers.ValidationError('اختر منتجاً واحداً على الأقل.')
        if len(value) > 200:
            raise serializers.ValidationError('عدد المنتجات كبير جداً دفعة واحدة.')
        return value
