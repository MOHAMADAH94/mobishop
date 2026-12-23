from django.contrib.auth import get_user_model
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from core.audit import log_audit
from core.models import AuditLog
from core.throttles import AuthLoginThrottle, AuthRegisterThrottle
from users.activation import get_valid_activation
from users.serializers import RegisterSerializer, UserSerializer

User = get_user_model()


class LoginView(TokenObtainPairView):
    throttle_classes = [AuthLoginThrottle]

    def post(self, request, *args, **kwargs):
        from rest_framework.exceptions import AuthenticationFailed
        try:
            response = super().post(request, *args, **kwargs)
        except AuthenticationFailed:
            username = request.data.get('username') or ''
            password = request.data.get('password') or ''
            inactive = User.objects.filter(username=username, is_active=False).first()
            if inactive and inactive.check_password(password):
                return Response(
                    {'detail': 'تم حذف هذا الحساب من المتجر. تواصل مع مالك المتجر.'},
                    status=status.HTTP_403_FORBIDDEN,
                )
            raise
        if response.status_code != status.HTTP_200_OK:
            return response
        from stores.models import Store, StoreMembership

        token = RefreshToken(response.data['refresh'])
        user = User.objects.filter(pk=token.get('user_id')).first()
        if user is None or user.is_superuser:
            return response
        memberships = StoreMembership.objects.filter(user=user)
        if memberships.exists() and not memberships.filter(is_active=True).exists() and not Store.objects.filter(owner=user).exists():
            return Response(
                {'detail': 'تم تعطيل هذا الحساب مؤقتاً. تواصل مع مالك المتجر.'},
                status=status.HTTP_403_FORBIDDEN,
            )
        return response


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    throttle_classes = [AuthRegisterThrottle]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        return Response({
            'user': UserSerializer(user).data,
            'tokens': {
                'refresh': str(refresh),
                'access': str(refresh.access_token),
            },
        }, status=status.HTTP_201_CREATED)


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user


class ActivateAccountView(APIView):
    permission_classes = [AllowAny]

    def get(self, request, token):
        activation = get_valid_activation(token)
        if not activation:
            return Response({'detail': 'رابط التفعيل غير صالح أو منتهٍ.'}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            'username': activation.user.username,
            'first_name': activation.user.first_name,
        })

    def post(self, request, token):
        from django.contrib.auth.password_validation import validate_password
        from django.core.exceptions import ValidationError as DjangoValidationError
        from django.utils import timezone

        activation = get_valid_activation(token)
        if not activation:
            return Response({'detail': 'رابط التفعيل غير صالح أو منتهٍ.'}, status=status.HTTP_400_BAD_REQUEST)

        password = str(request.data.get('password') or '')
        confirm = str(request.data.get('password_confirm') or '')
        if len(password) < 8:
            return Response({'password': 'كلمة المرور يجب أن تكون 8 أحرف على الأقل.'}, status=status.HTTP_400_BAD_REQUEST)
        if password != confirm:
            return Response({'password_confirm': 'كلمات المرور غير متطابقة.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_password(password, activation.user)
        except DjangoValidationError as exc:
            return Response({'password': list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)

        user = activation.user
        user.set_password(password)
        user.save(update_fields=['password'])
        activation.used_at = timezone.now()
        activation.save(update_fields=['used_at'])
        return Response({'detail': 'تم تفعيل الحساب. يمكنك تسجيل الدخول الآن.', 'username': user.username})


class LoginAuditView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        log_audit(request, AuditLog.Action.LOGIN, 'User', request.user.id)
        return Response({'detail': 'ok'})


urlpatterns_auth = [
    ('register/', RegisterView.as_view()),
]

# Re-export JWT views in urls.py
