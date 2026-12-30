from django.urls import path

from telegram.views import (
    TelegramDisconnectView,
    TelegramLinkView,
    TelegramPreferencesView,
    TelegramStatusView,
    TelegramTestView,
    TelegramWebhookView,
)

urlpatterns = [
    path('status/', TelegramStatusView.as_view(), name='telegram-status'),
    path('link/', TelegramLinkView.as_view(), name='telegram-link'),
    path('disconnect/', TelegramDisconnectView.as_view(), name='telegram-disconnect'),
    path('preferences/', TelegramPreferencesView.as_view(), name='telegram-preferences'),
    path('test/', TelegramTestView.as_view(), name='telegram-test'),
    path('webhook/', TelegramWebhookView.as_view(), name='telegram-webhook'),
]
