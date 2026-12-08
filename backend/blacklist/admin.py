from django.contrib import admin

from blacklist.models import BlacklistedDevice


@admin.register(BlacklistedDevice)
class BlacklistedDeviceAdmin(admin.ModelAdmin):
    list_display = ('imei', 'phone_model', 'store_name', 'reporter_username', 'created_at')
    list_filter = ('created_at',)
    search_fields = ('imei', 'phone_model', 'store_name', 'reporter_username')
    autocomplete_fields = ('store', 'reported_by')
    readonly_fields = ('created_at',)
    list_select_related = ('store', 'reported_by')
