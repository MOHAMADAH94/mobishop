from django.contrib import admin, messages
from django.contrib.admin import helpers
from django.contrib.admin.utils import unquote
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html

from stores.models import Employee, Role, Store, StoreCurrency, StoreMembership, StoreSettings, Subscription
from users.services import purge_store_and_maybe_owner, purge_user_account, preview_user_purge

User = get_user_model()


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = (
        'name', 'owner', 'owner_link', 'business_type', 'currency',
        'active_members', 'employees_count', 'catalog_enabled', 'store_app_enabled',
        'ai_assistant_enabled', 'blacklist_enabled', 'compat_enabled',
        'label_printing_enabled', 'telegram_enabled', 'is_active',
    )
    list_filter = (
        'business_type', 'is_active', 'catalog_enabled', 'store_app_enabled',
        'ai_assistant_enabled', 'blacklist_enabled', 'compat_enabled',
        'label_printing_enabled', 'telegram_enabled',
    )
    list_editable = (
        'catalog_enabled', 'store_app_enabled', 'ai_assistant_enabled',
        'blacklist_enabled', 'compat_enabled', 'label_printing_enabled',
        'telegram_enabled',
    )
    search_fields = ('name', 'owner__username', 'owner__email', 'phone')
    autocomplete_fields = ('owner',)
    list_select_related = ('owner',)
    actions = ('purge_store_and_owner',)

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.annotate(
            _members=Count('memberships', filter=Q(memberships__is_active=True), distinct=True),
            _employees=Count('employees', distinct=True),
        )

    @admin.display(description='المالك (رابط)', ordering='owner__username')
    def owner_link(self, obj):
        return format_html(
            '<a href="{}?user={}">تقرير {}</a>',
            '/admin/platform-reports/',
            obj.owner_id,
            obj.owner.username,
        )

    @admin.display(description='أعضاء نشطون', ordering='_members')
    def active_members(self, obj):
        return getattr(obj, '_members', '—')

    @admin.display(description='موظفون', ordering='_employees')
    def employees_count(self, obj):
        return getattr(obj, '_employees', '—')

    @admin.action(description='حذف المتجر (+ المالك إن لم يعد له متاجر)')
    def purge_store_and_owner(self, request, queryset):
        """
        يحذف المتجر وكل بياناته. إذا لم يعد المالك يملك متاجر/عضويات أخرى
        وليس staff/superuser، يُحذف حسابه أيضاً.
        """
        if not request.user.is_superuser:
            self.message_user(
                request,
                'هذا الإجراء متاح لمديري النظام فقط.',
                level=messages.ERROR,
            )
            return

        action_name = 'purge_store_and_owner'
        back_url = reverse('admin:stores_store_changelist')

        if request.POST.get('apply'):
            confirm = (request.POST.get('confirm_text') or '').strip()
            if confirm != 'DELETE':
                self.message_user(
                    request,
                    'لم يتم الحذف: يجب كتابة DELETE للتأكيد.',
                    level=messages.ERROR,
                )
                return redirect(back_url)

            for store in queryset.select_related('owner'):
                name = store.name
                owner_name = store.owner.username if store.owner_id else '—'
                result = purge_store_and_maybe_owner(
                    store, actor=request.user, delete_owner_if_empty=True,
                )
                if result.get('owner_deleted'):
                    self.message_user(
                        request,
                        f'حُذف المتجر «{name}» والمالك «{result["owner_username"]}».',
                        level=messages.SUCCESS,
                    )
                else:
                    self.message_user(
                        request,
                        f'حُذف المتجر «{name}» (المالك «{owner_name}» بقي لأن له متاجر/عضويات أخرى أو صلاحيات إدارية).',
                        level=messages.SUCCESS,
                    )
            return None

        stores = list(queryset.select_related('owner'))
        context = {
            **self.admin_site.each_context(request),
            'title': 'تأكيد حذف المتجر',
            'queryset': stores,
            'stores': stores,
            'opts': self.model._meta,
            'action_checkbox_name': helpers.ACTION_CHECKBOX_NAME,
            'action_name': action_name,
            'back_url': back_url,
        }
        return TemplateResponse(
            request,
            'admin/stores/purge_store_confirmation.html',
            context,
        )


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    """
    حذف الاشتراك = حذف كامل: المتجر وكل بياناته + المالك (+ موظفوه المرتبطون به فقط).
    يحل محل حذف Django الافتراضي الذي كان يمسح الاشتراك وحده.
    """

    list_display = ('store', 'owner_name', 'status', 'trial_ends_at', 'expires_at')
    list_filter = ('status',)
    search_fields = ('store__name', 'store__owner__username')
    autocomplete_fields = ('store',)
    list_select_related = ('store', 'store__owner')
    actions = ('purge_subscription_and_user',)

    @admin.display(description='المالك', ordering='store__owner__username')
    def owner_name(self, obj):
        return obj.store.owner.username if obj.store_id and obj.store.owner_id else '—'

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop('delete_selected', None)
        return actions

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser

    def get_urls(self):
        custom = [
            path(
                '<path:object_id>/purge/',
                self.admin_site.admin_view(self.purge_view),
                name='stores_subscription_purge',
            ),
        ]
        return custom + super().get_urls()

    def delete_view(self, request, object_id, extra_context=None):
        """زر «حذف» في صفحة الاشتراك يفتح صفحة الحذف الكامل."""
        return redirect(reverse('admin:stores_subscription_purge', args=[object_id]))

    def purge_view(self, request, object_id):
        if not request.user.is_superuser:
            raise PermissionDenied
        sub = self.get_queryset(request).filter(pk=unquote(object_id)).first()
        back_url = reverse('admin:stores_subscription_changelist')
        if sub is None:
            self.message_user(request, 'الاشتراك غير موجود.', level=messages.ERROR)
            return redirect(back_url)
        return self._purge_flow(request, [sub], action_name=None, back_url=back_url)

    @admin.action(description='حذف الاشتراك (+ المتجر والمالك وكل بياناتهم)')
    def purge_subscription_and_user(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(
                request, 'هذا الإجراء متاح لمديري النظام فقط.', level=messages.ERROR,
            )
            return None
        return self._purge_flow(
            request,
            list(queryset.select_related('store', 'store__owner')),
            action_name='purge_subscription_and_user',
            back_url=reverse('admin:stores_subscription_changelist'),
        )

    def _purge_flow(self, request, subscriptions, *, action_name, back_url):
        if request.method == 'POST' and request.POST.get('apply'):
            confirm = (request.POST.get('confirm_text') or '').strip()
            if confirm != 'DELETE':
                self.message_user(
                    request, 'لم يتم الحذف: يجب كتابة DELETE للتأكيد.', level=messages.ERROR,
                )
                return redirect(back_url)
            self._apply_purge(request, subscriptions)
            return redirect(back_url)

        items = []
        for sub in subscriptions:
            owner = sub.store.owner
            items.append({
                'subscription': sub,
                'store': sub.store,
                'owner': owner,
                'preview': preview_user_purge(owner, actor=request.user),
            })
        context = {
            **self.admin_site.each_context(request),
            'title': 'تأكيد حذف الاشتراك',
            'items': items,
            'queryset': subscriptions,
            'opts': self.model._meta,
            'action_checkbox_name': helpers.ACTION_CHECKBOX_NAME,
            'action_name': action_name,
            'back_url': back_url,
        }
        return TemplateResponse(
            request, 'admin/stores/purge_subscription_confirmation.html', context,
        )

    def _apply_purge(self, request, subscriptions):
        for sub in subscriptions:
            # قد يكون اشتراك سابق في نفس الدفعة حذف هذا المتجر مع مالكه.
            if not Subscription.objects.filter(pk=sub.pk).exists():
                continue
            store = sub.store
            owner = store.owner
            store_name = store.name
            preview = preview_user_purge(owner, actor=request.user)
            if preview.can_purge:
                result = purge_user_account(owner, actor=request.user)
                extra = ''
                if result.deleted_orphan_usernames:
                    extra = ' + موظفون: ' + '، '.join(result.deleted_orphan_usernames)
                self.message_user(
                    request,
                    f'حُذف الاشتراك والمتجر «{store_name}» والمالك «{result.username}»'
                    f' وكل بياناتهم{extra}.',
                    level=messages.SUCCESS,
                )
            else:
                purge_store_and_maybe_owner(
                    store, actor=request.user, delete_owner_if_empty=False,
                )
                self.message_user(
                    request,
                    f'حُذف الاشتراك والمتجر «{store_name}» فقط. '
                    f'المالك بقي: {preview.blocked_reason}',
                    level=messages.WARNING,
                )


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = ('code', 'name')
    search_fields = ('code', 'name')


@admin.register(StoreMembership)
class StoreMembershipAdmin(admin.ModelAdmin):
    list_display = ('user', 'store', 'role', 'is_active', 'joined_at', 'reports_link')
    list_filter = ('role', 'is_active')
    search_fields = ('user__username', 'user__email', 'store__name')
    autocomplete_fields = ('user', 'store', 'role')
    list_select_related = ('user', 'store', 'role')

    @admin.display(description='التقارير')
    def reports_link(self, obj):
        return format_html(
            '<a href="{}?user={}&store={}">عرض الارتباط</a>',
            '/admin/platform-reports/',
            obj.user_id,
            obj.store_id,
        )


@admin.register(StoreSettings)
class StoreSettingsAdmin(admin.ModelAdmin):
    list_display = ('store', 'tax_rate', 'low_stock_threshold')
    autocomplete_fields = ('store',)


@admin.register(StoreCurrency)
class StoreCurrencyAdmin(admin.ModelAdmin):
    list_display = ('store', 'code', 'rate_to_base', 'is_active', 'updated_at')
    list_filter = ('is_active', 'code')
    autocomplete_fields = ('store',)


@admin.register(Employee)
class EmployeeAdmin(admin.ModelAdmin):
    list_display = ('user', 'store', 'hire_date', 'reports_link')
    search_fields = ('user__username', 'user__email', 'store__name')
    autocomplete_fields = ('user', 'store', 'membership')
    list_select_related = ('user', 'store')

    @admin.display(description='التقارير')
    def reports_link(self, obj):
        return format_html(
            '<a href="{}?user={}&store={}">عرض الارتباط</a>',
            '/admin/platform-reports/',
            obj.user_id,
            obj.store_id,
        )
