from django.contrib.auth import get_user_model
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.audit import log_audit
from core.models import AuditLog
from core.permissions import HasPermission, HasStoreAccess, IsStoreOwner
from core.store_context import ensure_store_context
from stores.models import Employee, Role, Store, StoreMembership, StoreSettings
from core.role_permissions import CONFIGURABLE_ROLES, PERMISSION_LABELS, get_effective_permissions
from stores.serializers import (
    EmployeeInviteSerializer,
    RoleSerializer,
    StoreCreateSerializer,
    StoreDetailSerializer,
    StoreListSerializer,
    StoreMembershipSerializer,
    StoreRolePermissionSerializer,
    StoreSettingsSerializer,
    StoreUpdateSerializer,
)

User = get_user_model()


class MyStoresView(generics.ListAPIView):
    serializer_class = StoreListSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        return Store.objects.filter(
            memberships__user=self.request.user,
            memberships__is_active=True,
            is_active=True,
        ).distinct()


class StoreCreateView(generics.CreateAPIView):
    serializer_class = StoreCreateSerializer
    permission_classes = [IsAuthenticated]

    def perform_create(self, serializer):
        store = serializer.save()
        log_audit(self.request, AuditLog.Action.CREATE, 'Store', store.id, {'name': store.name})


class StoreDetailView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated, HasStoreAccess]

    def get_permissions(self):
        if self.request.method in ('PUT', 'PATCH'):
            return [IsAuthenticated(), HasStoreAccess(), HasPermission('settings')()]
        return super().get_permissions()

    def get_serializer_class(self):
        if self.request.method in ('PUT', 'PATCH'):
            return StoreUpdateSerializer
        return StoreDetailSerializer

    def get_object(self):
        return ensure_store_context(self.request)


class StoreSettingsView(generics.RetrieveUpdateAPIView):
    serializer_class = StoreSettingsSerializer
    permission_classes = [IsAuthenticated, HasStoreAccess, HasPermission('settings')]

    def get_object(self):
        store = ensure_store_context(self.request)
        settings, _ = StoreSettings.objects.get_or_create(store=store)
        return settings


class StoreMembershipViewSet(viewsets.ModelViewSet):
    serializer_class = StoreMembershipSerializer
    permission_classes = [IsAuthenticated, HasStoreAccess, IsStoreOwner]
    pagination_class = None

    def get_queryset(self):
        store = ensure_store_context(self.request)
        return StoreMembership.objects.filter(store=store).select_related('user', 'role')

    def _guard_owner(self, instance):
        if instance.user_id == instance.store.owner_id or instance.role.code == Role.Code.OWNER:
            from rest_framework.exceptions import ValidationError
            raise ValidationError('لا يمكن تعطيل مالك المتجر أو حذفه.')

    def perform_update(self, serializer):
        self._guard_owner(serializer.instance)
        role = serializer.validated_data.get('role')
        if role is not None and role.code == Role.Code.OWNER:
            from rest_framework.exceptions import ValidationError
            raise ValidationError('لا يمكن تحويل الموظف إلى مالك.')
        serializer.save()

    def perform_destroy(self, instance):
        self._guard_owner(instance)
        from django.utils import timezone
        from users.models import AccountActivation

        user = instance.user
        instance.delete()
        still_member = StoreMembership.objects.filter(user=user).exists()
        owns_store = Store.objects.filter(owner=user).exists()
        if not still_member and not owns_store:
            AccountActivation.objects.filter(user=user, used_at__isnull=True).update(used_at=timezone.now())
            if user.is_active and not user.is_superuser:
                user.is_active = False
                user.save(update_fields=['is_active'])

    @action(detail=True, methods=['post'])
    def suspend(self, request, pk=None):
        membership = self.get_object()
        self._guard_owner(membership)
        membership.is_active = False
        membership.save(update_fields=['is_active'])
        return Response(StoreMembershipSerializer(membership, context=self.get_serializer_context()).data)

    @action(detail=True, methods=['post'])
    def resume(self, request, pk=None):
        membership = self.get_object()
        self._guard_owner(membership)
        membership.is_active = True
        membership.save(update_fields=['is_active'])
        user = membership.user
        if not user.is_active:
            user.is_active = True
            user.save(update_fields=['is_active'])
        return Response(StoreMembershipSerializer(membership, context=self.get_serializer_context()).data)

    @action(detail=True, methods=['post'], url_path='activation-link')
    def activation_link(self, request, pk=None):
        membership = self.get_object()
        if membership.user.has_usable_password():
            return Response(
                {'detail': 'هذا الحساب مفعّل مسبقاً.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        from users.activation import issue_activation
        activation = issue_activation(membership.user)
        payload = StoreMembershipSerializer(membership).data
        payload['activation_token'] = activation.token
        payload['activation_expires_at'] = activation.expires_at.isoformat()
        return Response(payload)


class EmployeeInviteView(APIView):
    permission_classes = [IsAuthenticated, HasStoreAccess, IsStoreOwner]

    def post(self, request):
        store = ensure_store_context(request)
        if not store:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('يجب اختيار متجر أولاً.')

        serializer = EmployeeInviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        email = data.get('email') or ''
        requested_username = data.get('username') or ''
        email_user = User.objects.filter(email__iexact=email).first() if email else None
        username_user = (
            User.objects.filter(username__iexact=requested_username).first()
            if requested_username else None
        )
        if email_user and username_user and email_user.id != username_user.id:
            return Response(
                {'detail': 'البريد واسم المستخدم يعودان لحسابين مختلفين.'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = email_user or username_user

        if not user:
            base_username = requested_username or (email.split('@')[0].replace('.', '_')[:30] if email else 'employee')
            username = base_username
            if requested_username and User.objects.filter(username__iexact=requested_username).exists():
                return Response({'username': 'اسم المستخدم مستخدم مسبقاً.'}, status=status.HTTP_400_BAD_REQUEST)
            counter = 1
            while User.objects.filter(username=username).exists():
                username = f'{base_username}{counter}'[:150]
                counter += 1
            user = User.objects.create(
                username=username,
                email=email,
                first_name=data.get('first_name', ''),
                last_name=data.get('last_name', ''),
            )
            user.set_unusable_password()
            user.save()
        elif data.get('first_name') or data.get('last_name'):
            if data.get('first_name'):
                user.first_name = data['first_name']
            if data.get('last_name'):
                user.last_name = data['last_name']
            user.save(update_fields=['first_name', 'last_name'])

        role = Role.objects.filter(pk=data['role_id']).first()
        if not role:
            return Response({'role_id': 'الدور غير موجود.'}, status=status.HTTP_400_BAD_REQUEST)
        if role.code == Role.Code.OWNER:
            return Response({'detail': 'لا يمكن دعوة مالك.'}, status=status.HTTP_400_BAD_REQUEST)
        if user.id == request.user.id:
            return Response({'detail': 'لا يمكن دعوة حسابك الحالي.'}, status=status.HTTP_400_BAD_REQUEST)
        if not user.is_active:
            user.is_active = True
            user.save(update_fields=['is_active'])
        membership, _ = StoreMembership.objects.update_or_create(
            store=store,
            user=user,
            defaults={'role': role, 'is_active': True},
        )
        Employee.objects.get_or_create(
            store=store,
            user=user,
            defaults={'membership': membership},
        )
        payload = StoreMembershipSerializer(membership).data
        if not user.has_usable_password():
            from users.activation import issue_activation
            activation = issue_activation(user)
            payload['activation_token'] = activation.token
            payload['activation_expires_at'] = activation.expires_at.isoformat()
        return Response(payload, status=status.HTTP_201_CREATED)


class RolesListView(generics.ListAPIView):
    queryset = Role.objects.all()
    serializer_class = RoleSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        store = ensure_store_context(self.request)
        if store:
            ctx['store'] = store
        return ctx


class StoreExportExcelView(APIView):
    """تصدير بيانات المتجر إلى Excel (للمالك فقط)."""

    permission_classes = [IsAuthenticated, HasStoreAccess, IsStoreOwner]

    def get(self, request):
        store = ensure_store_context(request)
        if not store:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied('يجب اختيار متجر أولاً.')
        try:
            from stores.export import excel_http_response
        except ImportError:
            return Response(
                {'detail': 'مكتبة Excel غير مثبتة على الخادم. نفّذ: pip install -r requirements-hosting.txt'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        try:
            log_audit(request, AuditLog.Action.UPDATE, 'Store', store.id, {'export': 'xlsx'})
            return excel_http_response(store)
        except Exception:
            import logging
            logging.getLogger(__name__).exception('Store Excel export failed')
            return Response(
                {'detail': 'فشل تصدير البيانات. تأكد من تحديث الباك اند وتشغيل migrate.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class StoreCurrenciesView(APIView):
    """عرض وتحديث العملات وأسعار الصرف."""

    def get_permissions(self):
        if self.request.method == 'GET':
            return [IsAuthenticated(), HasStoreAccess()]
        return [IsAuthenticated(), HasStoreAccess(), IsStoreOwner()]

    def get(self, request):
        from stores.currency_service import serialize_currencies

        store = ensure_store_context(request)
        return Response(serialize_currencies(store))

    def put(self, request):
        from stores.serializers import StoreCurrenciesUpdateSerializer, serialize_currencies

        store = ensure_store_context(request)
        serializer = StoreCurrenciesUpdateSerializer(
            data=request.data,
            context={'store': store, 'user': request.user},
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.save()
        log_audit(request, AuditLog.Action.UPDATE, 'StoreCurrency', store.id, {'currencies': 'updated'})
        return Response(data)


class StoreRolePermissionsView(APIView):
    """عرض وتعديل صلاحيات الأدوار للمتجر (للمالك فقط)."""

    permission_classes = [IsAuthenticated, HasStoreAccess, IsStoreOwner]

    def get(self, request):
        store = ensure_store_context(request)
        roles = Role.objects.filter(code__in=CONFIGURABLE_ROLES)
        return Response({
            'available_permissions': [
                {'code': code, 'label': label}
                for code, label in PERMISSION_LABELS.items()
                if code != 'team'
            ],
            'roles': [
                {
                    'role': RoleSerializer(role, context={'store': store}).data,
                    'permissions': get_effective_permissions(store, role),
                }
                for role in roles
            ],
        })

    def put(self, request):
        store = ensure_store_context(request)
        serializer = StoreRolePermissionSerializer(data=request.data, context={'store': store})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        role = Role.objects.get(code=serializer.validated_data['role_code'])
        return Response({
            'role': RoleSerializer(role, context={'store': store}).data,
            'permissions': get_effective_permissions(store, role),
        })


class StoreCashboxView(APIView):
    """رصيد الصندوق النقدي لكل عملة (محسوب + رصيد افتتاحي)."""

    def get_permissions(self):
        if self.request.method == 'GET':
            return [IsAuthenticated(), HasStoreAccess(), HasPermission('cashbox')()]
        return [IsAuthenticated(), HasStoreAccess(), IsStoreOwner()]

    def get(self, request):
        from stores.cashbox import compute_cashbox

        store = ensure_store_context(request)
        try:
            return Response(compute_cashbox(
                store,
                request.query_params.get('date_from'),
                request.query_params.get('date_to'),
            ))
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    def post(self, request):
        from stores.cashbox import compute_cashbox, set_opening_cash_balance

        store = ensure_store_context(request)
        code = (request.data.get('code') or '').strip()
        amount = request.data.get('opening')
        if not code:
            return Response({'detail': 'حدد رمز العملة.'}, status=status.HTTP_400_BAD_REQUEST)
        if amount is None:
            return Response({'detail': 'حدد الرصيد الافتتاحي.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            set_opening_cash_balance(store, code, amount)
        except ValueError as exc:
            return Response({'detail': str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        log_audit(
            request, AuditLog.Action.UPDATE, 'StoreCurrency', store.id,
            {'opening_cash': str(amount), 'code': code},
        )
        return Response(compute_cashbox(store))
