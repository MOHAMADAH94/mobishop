import re

from rest_framework import serializers

from blacklist.models import BlacklistedDevice


IMEI_RE = re.compile(r'^\d{14,17}$')


def normalize_imei(value: str) -> str:
    digits = re.sub(r'\D', '', (value or '').strip())
    return digits


class BlacklistedDeviceSerializer(serializers.ModelSerializer):
    store_name = serializers.SerializerMethodField()
    reported_by_username = serializers.SerializerMethodField()
    is_mine = serializers.SerializerMethodField()

    class Meta:
        model = BlacklistedDevice
        fields = (
            'id',
            'imei',
            'phone_model',
            'store',
            'store_name',
            'reported_by',
            'reported_by_username',
            'is_mine',
            'created_at',
        )
        read_only_fields = (
            'id',
            'store',
            'store_name',
            'reported_by',
            'reported_by_username',
            'is_mine',
            'created_at',
        )

    def get_store_name(self, obj):
        return obj.store.name if obj.store_id else obj.store_name

    def get_reported_by_username(self, obj):
        return obj.reported_by.username if obj.reported_by_id else obj.reporter_username

    def get_is_mine(self, obj):
        store = self.context.get('store')
        return bool(store and obj.store_id == store.id)

    def validate_imei(self, value):
        imei = normalize_imei(value)
        if not IMEI_RE.match(imei):
            raise serializers.ValidationError(
                'رقم الـ IMEI يجب أن يكون بين 14 و 17 رقماً (IMEI الأول فقط).',
            )
        return imei

    def validate_phone_model(self, value):
        name = (value or '').strip()
        if len(name) < 2:
            raise serializers.ValidationError('أدخل نوع الجوال (مثال: iPhone 13 أو Galaxy A54).')
        return name[:120]

    def validate(self, attrs):
        imei = attrs.get('imei') or getattr(self.instance, 'imei', None)
        if imei and BlacklistedDevice.objects.filter(imei=imei).exists():
            if not self.instance or self.instance.imei != imei:
                raise serializers.ValidationError(
                    {'imei': 'هذا الجهاز مسجّل مسبقاً في القائمة السوداء المشتركة.'},
                )
        return attrs


class BlacklistSearchSerializer(serializers.Serializer):
    imei = serializers.CharField()

    def validate_imei(self, value):
        imei = normalize_imei(value)
        if not IMEI_RE.match(imei):
            raise serializers.ValidationError(
                'رقم الـ IMEI يجب أن يكون بين 14 و 17 رقماً.',
            )
        return imei
