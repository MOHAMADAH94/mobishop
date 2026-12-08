from django.urls import path

from blacklist.views import (
    BlacklistedDeviceDestroyView,
    BlacklistedDeviceListCreateView,
    BlacklistSearchView,
)

urlpatterns = [
    path('', BlacklistedDeviceListCreateView.as_view(), name='blacklist-list'),
    path('search/', BlacklistSearchView.as_view(), name='blacklist-search'),
    path('<int:pk>/', BlacklistedDeviceDestroyView.as_view(), name='blacklist-detail'),
]
