from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from core.sale_economics import summarize_sales
from sales.models import Sale
from stores.models import Store, Subscription
from telegram.notifications import (
    deliver_store_event,
    format_money,
    retry_failed_deliveries,
)
from telegram.models import TelegramNotificationPreference


class Command(BaseCommand):
    help = 'Retry Telegram deliveries and send daily summaries plus subscription warnings.'

    def handle(self, *args, **options):
        retried = retry_failed_deliveries()
        summaries = self._daily_summaries()
        warnings = self._subscription_warnings()
        self.stdout.write(
            f'retried={retried} summaries={summaries} subscription_warnings={warnings}'
        )

    def _daily_summaries(self):
        day = timezone.localdate() - timedelta(days=1)
        start = timezone.make_aware(datetime.combine(day, time.min))
        end = start + timedelta(days=1)
        sent = 0
        for store in Store.objects.filter(is_active=True):
            sales = Sale.objects.filter(
                store=store,
                created_at__gte=start,
                created_at__lt=end,
            ).exclude(status=Sale.Status.CANCELLED)
            count = sales.count()
            revenue, cogs, profit = summarize_sales(sales)
            text = (
                f'ملخص مبيعات يوم {day.isoformat()}\n'
                f'المتجر: {store.name}\n'
                f'عدد الفواتير: {count}\n'
                f'صافي المبيعات: {format_money(revenue, store.currency)}\n'
                f'تكلفة البضاعة: {format_money(cogs, store.currency)}\n'
                f'الربح: {format_money(profit, store.currency)}'
            )
            deliver_store_event(
                store.id,
                TelegramNotificationPreference.Kind.DAILY_SUMMARY,
                f'daily_summary:{store.id}:{day.isoformat()}',
                text,
            )
            sent += 1
        return sent

    def _subscription_warnings(self):
        now = timezone.now()
        horizon = now + timedelta(days=3)
        sent = 0
        subscriptions = Subscription.objects.select_related('store').filter(store__is_active=True)
        for sub in subscriptions:
            ends = sub.expires_at or sub.trial_ends_at
            if ends is None or ends < now or ends > horizon:
                continue
            store = sub.store
            text = (
                f'تذكير اشتراك\n'
                f'المتجر: {store.name}\n'
                f'ينتهي الاشتراك في: {timezone.localtime(ends).strftime("%Y-%m-%d %H:%M")}'
            )
            deliver_store_event(
                store.id,
                TelegramNotificationPreference.Kind.SUBSCRIPTION,
                f'subscription:{store.id}:{ends.date().isoformat()}',
                text,
            )
            sent += 1
        return sent
