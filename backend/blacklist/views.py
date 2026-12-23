from rest_framework import generics
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from blacklist.features import is_blacklist_feature_enabled
from blacklist.models import BlacklistedDevice
from blacklist.serializers import BlacklistedDeviceSerializer, BlacklistSearchSerializer
from core.mixins import StoreQuerysetMixin
from core.permissions import HasPermission, HasStoreAccess


def _require_blacklist(store):
    store.refresh_from_db(fields=['blacklist_enabled', 'is_active'])
    if not is_blacklist_feature_enabled(store):
        raise PermissionDenied(
            'ميزة القائمة السوداء غير مفعّلة لهذا المتجر. تواصل مع إدارة المنصة.',
        )


class BlacklistFeatureMixin(StoreQuerysetMixin):
    permission_classes = [HasStoreAccess, HasPermission('blacklist')]

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        _require_blacklist(self.get_store())


class BlacklistedDeviceListCreateView(BlacklistFeatureMixin, generics.ListCreateAPIView):
    """List reports by current store, or add a shared blacklist entry."""

    serializer_class = BlacklistedDeviceSerializer

    def get_queryset(self):
        return BlacklistedDevice.objects.filter(store=self.get_store()).select_related(
            'store', 'reported_by',
        )

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx['store'] = self.get_store()
        return ctx

    def perform_create(self, serializer):
        store = self.get_store()
        serializer.save(
            store=store,
            reported_by=self.request.user,
            store_name=store.name,
            reporter_username=self.request.user.username,
        )


class BlacklistedDeviceDestroyView(BlacklistFeatureMixin, generics.DestroyAPIView):
    """Only the reporting store can remove its own entry."""

    serializer_class = BlacklistedDeviceSerializer

    def get_queryset(self):
        return BlacklistedDevice.objects.filter(store=self.get_store())


class BlacklistSearchView(BlacklistFeatureMixin, APIView):
    """Search the shared blacklist by primary IMEI."""

    def get(self, request):
        serializer = BlacklistSearchSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        imei = serializer.validated_data['imei']
        device = (
            BlacklistedDevice.objects.filter(imei=imei)
            .select_related('store', 'reported_by')
            .first()
        )
        if not device:
            return Response({
                'found': False,
                'imei': imei,
                'message': 'الجهاز غير مسجّل في القائمة السوداء.',
            })
        data = BlacklistedDeviceSerializer(
            device,
            context={'request': request, 'store': self.get_store()},
        ).data
        return Response({
            'found': True,
            'imei': imei,
            'message': 'تحذير: هذا الجهاز مسجّل كجهاز مشبوه/مسروق — يُفضّل عدم التعامل به.',
            'device': data,
        })
