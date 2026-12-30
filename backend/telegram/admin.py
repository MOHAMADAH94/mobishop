from django.contrib import admin

from telegram.client import bot_configured
from telegram.models import TelegramConnection, TelegramNotificationLog, TelegramNotificationPreference


@admin.register(TelegramConnection)
class TelegramConnectionAdmin(admin.ModelAdmin):
    list_display = ('store', 'user', 'telegram_username', 'status', 'linked_at', 'last_interaction_at')
    list_filter = ('status', 'store')
    search_fields = ('user__username', 'store__name', 'telegram_username')
    readonly_fields = (
        'user', 'store', 'chat_id', 'telegram_username', 'status',
        'created_at', 'linked_at', 'last_interaction_at', 'disconnected_at',
    )

    def changelist_view(self, request, extra_context=None):
        extra_context = extra_context or {}
        extra_context['title'] = (
            'اتصالات تيليغرام — البوت مهيأ'
            if bot_configured()
            else 'اتصالات تيليغرام — البوت غير مهيأ'
        )
        return super().changelist_view(request, extra_context=extra_context)


@admin.register(TelegramNotificationPreference)
class TelegramNotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = ('store', 'user', 'kind', 'enabled', 'updated_at')
    list_filter = ('kind', 'enabled', 'store')


@admin.register(TelegramNotificationLog)
class TelegramNotificationLogAdmin(admin.ModelAdmin):
    list_display = ('store', 'user', 'kind', 'status', 'attempts', 'created_at', 'delivered_at')
    list_filter = ('status', 'kind', 'store')
    readonly_fields = (
        'connection', 'store', 'user', 'kind', 'event_key', 'message_text',
        'status', 'telegram_message_id', 'error_message', 'attempts',
        'created_at', 'delivered_at',
    )
