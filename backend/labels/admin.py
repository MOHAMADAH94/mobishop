from django.contrib import admin

from labels.models import LabelPrintSettings, LabelTemplate


@admin.register(LabelTemplate)
class LabelTemplateAdmin(admin.ModelAdmin):
    list_display = ('name', 'store', 'kind', 'width_mm', 'height_mm', 'is_system', 'is_active')
    list_filter = ('kind', 'is_system', 'is_active')
    search_fields = ('name', 'store__name')
    autocomplete_fields = ('store',)


@admin.register(LabelPrintSettings)
class LabelPrintSettingsAdmin(admin.ModelAdmin):
    list_display = ('store', 'width_mm', 'height_mm', 'dpi', 'media_type', 'default_template')
    autocomplete_fields = ('store', 'default_template')
