from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from users.views import ActivateAccountView, LoginAuditView, LoginView, MeView, RegisterView

urlpatterns = [
    path('register/', RegisterView.as_view(), name='auth-register'),
    path('login/', LoginView.as_view(), name='auth-login'),
    path('refresh/', TokenRefreshView.as_view(), name='auth-refresh'),
    path('me/', MeView.as_view(), name='auth-me'),
    path('login-audit/', LoginAuditView.as_view(), name='auth-login-audit'),
    path('activate/<str:token>/', ActivateAccountView.as_view(), name='auth-activate'),
]
