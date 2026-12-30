import logging
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from core.role_permissions import get_effective_permissions
from stores.currency_service import quantize_currency_amount
from stores.models import StoreMembership
from telegram.client import TelegramAPIError, bot_configured, send_message
from telegram.models import (
    TelegramConnection,
    TelegramNotificationLog,
    TelegramNotificationPreference,
)

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5

KIND_PERMISSIONS = {
    TelegramNotificationPreference.Kind.LOW_STOCK: ('products', 'products_read', 'inventory'),
    TelegramNotificationPreference.Kind.SALE: ('sales', 'pos'),
    TelegramNotificationPreference.Kind.PURCHASE: ('purchases', 'purchases_read'),
    TelegramNotificationPreference.Kind.REPAIR: ('repairs',),
    TelegramNotificationPreference.Kind.SUBSCRIPTION: ('settings',),
    TelegramNotificationPreference.Kind.DAILY_SUMMARY: ('dashboard',),
    TelegramNotificationPreference.Kind.RECEIVABLE: ('customers', 'customers_read', 'sales', 'pos'),
    TelegramNotificationPreference.Kind.SALE_PAYMENT: ('sales', 'pos'),
    TelegramNotificationPreference.Kind.SALE_RETURN: ('sales_return', 'sales'),
    TelegramNotificationPreference.Kind.SALE_CANCEL: ('sales_cancel', 'sales'),
    TelegramNotificationPreference.Kind.PURCHASE_PAYMENT: ('purchases', 'purchases_read'),
    TelegramNotificationPreference.Kind.PURCHASE_CANCEL: ('purchases_cancel', 'purchases'),
    TelegramNotificationPreference.Kind.REPAIR_UPDATE: ('repairs',),
    TelegramNotificationPreference.Kind.REPAIR_PAYMENT: ('repairs',),
    TelegramNotificationPreference.Kind.EXPENSE: ('expenses', 'expenses_read'),
}

KIND_LABELS = {
    TelegramNotificationPreference.Kind.LOW_STOCK: 'تنبيه المخزون المنخفض',
    TelegramNotificationPreference.Kind.SALE: 'فاتورة بيع جديدة',
    TelegramNotificationPreference.Kind.PURCHASE: 'فاتورة شراء جديدة',
    TelegramNotificationPreference.Kind.REPAIR: 'سجل صيانة جديد',
    TelegramNotificationPreference.Kind.SUBSCRIPTION: 'تذكير انتهاء الاشتراك',
    TelegramNotificationPreference.Kind.DAILY_SUMMARY: 'ملخص المبيعات اليومي',
    TelegramNotificationPreference.Kind.RECEIVABLE: 'تنبيه دين عميل',
    TelegramNotificationPreference.Kind.SALE_PAYMENT: 'دفعة على فاتورة بيع',
    TelegramNotificationPreference.Kind.SALE_RETURN: 'مرتجع بيع',
    TelegramNotificationPreference.Kind.SALE_CANCEL: 'إلغاء فاتورة بيع',
    TelegramNotificationPreference.Kind.PURCHASE_PAYMENT: 'دفعة على فاتورة شراء',
    TelegramNotificationPreference.Kind.PURCHASE_CANCEL: 'إلغاء فاتورة شراء',
    TelegramNotificationPreference.Kind.REPAIR_UPDATE: 'تحديث حالة صيانة',
    TelegramNotificationPreference.Kind.REPAIR_PAYMENT: 'دفعة صيانة',
    TelegramNotificationPreference.Kind.EXPENSE: 'مصروف جديد',
}


def format_money(amount, currency):
    currency = (currency or '').upper()
    try:
        value = quantize_currency_amount(amount or 0, currency or 'USD')
    except Exception:
        value = Decimal(str(amount or 0))
    text = format(value, 'f')
    if '.' in text:
        text = text.rstrip('0').rstrip('.')
    return f'{text} {currency}'.strip()


def user_can_receive(store, user, kind):
    membership = StoreMembership.objects.select_related('role').filter(
        store=store, user=user, is_active=True,
    ).first()
    if membership is None:
        return False
    perms = get_effective_permissions(store, membership.role)
    if '*' in perms:
        return True
    needed = KIND_PERMISSIONS.get(kind, ())
    return any(code in perms for code in needed)


def preference_enabled(user, store, kind):
    pref = TelegramNotificationPreference.objects.filter(
        user=user, store=store, kind=kind,
    ).first()
    return bool(pref and pref.enabled)


def schedule_store_event(store, kind, event_key, text):
    """Send after the current transaction commits. Never raises to the caller."""

    def _run():
        try:
            deliver_store_event(store.id, kind, event_key, text)
        except Exception:
            logger.exception('Telegram notification failed for store %s', store.id)

    transaction.on_commit(_run)


def deliver_store_event(store_id, kind, event_key, text):
    if not bot_configured():
        return
    from stores.models import Store
    store = Store.objects.filter(pk=store_id).only('telegram_enabled', 'is_active').first()
    if store is None or not store.is_active or not store.telegram_enabled:
        return
    connections = TelegramConnection.objects.select_related('user', 'store').filter(
        store_id=store_id,
        status=TelegramConnection.Status.ACTIVE,
    ).exclude(chat_id='')
    for connection in connections:
        if connection.store_id != store_id:
            continue
        if not preference_enabled(connection.user, connection.store, kind):
            continue
        if not user_can_receive(connection.store, connection.user, kind):
            continue
        _deliver_one(connection, kind, event_key, text)


def _deliver_one(connection, kind, event_key, text):
    try:
        log, created = TelegramNotificationLog.objects.get_or_create(
            connection=connection,
            event_key=event_key,
            defaults={
                'store': connection.store,
                'user': connection.user,
                'kind': kind,
                'message_text': text,
                'status': TelegramNotificationLog.Status.PENDING,
            },
        )
    except IntegrityError:
        log = TelegramNotificationLog.objects.filter(
            connection=connection, event_key=event_key,
        ).first()
        created = False
    if log is None:
        return
    if not created and log.status in (
        TelegramNotificationLog.Status.SENT,
        TelegramNotificationLog.Status.SKIPPED,
        TelegramNotificationLog.Status.PERMANENT,
    ):
        return
    if log.attempts >= MAX_ATTEMPTS:
        log.status = TelegramNotificationLog.Status.PERMANENT
        log.save(update_fields=['status'])
        return

    # Re-check live connection state so a disconnect during delivery stops the message.
    connection.refresh_from_db()
    if connection.status != TelegramConnection.Status.ACTIVE or not connection.chat_id:
        log.status = TelegramNotificationLog.Status.SKIPPED
        log.error_message = 'الربط غير نشط.'
        log.save(update_fields=['status', 'error_message'])
        return
    if connection.store_id != log.store_id or connection.user_id != log.user_id:
        log.status = TelegramNotificationLog.Status.SKIPPED
        log.error_message = 'الربط لا يطابق المتجر.'
        log.save(update_fields=['status', 'error_message'])
        return

    log.attempts += 1
    try:
        result = send_message(connection.chat_id, text)
    except TelegramAPIError as exc:
        log.error_message = str(exc)[:300]
        if exc.permanent or log.attempts >= MAX_ATTEMPTS:
            log.status = TelegramNotificationLog.Status.PERMANENT
        else:
            log.status = TelegramNotificationLog.Status.FAILED
        log.save(update_fields=['attempts', 'status', 'error_message'])
        if exc.status_code == 403:
            connection.status = TelegramConnection.Status.BLOCKED
            connection.save(update_fields=['status'])
        return

    message_id = ''
    if isinstance(result, dict) and result.get('message_id') is not None:
        message_id = str(result.get('message_id'))
    log.status = TelegramNotificationLog.Status.SENT
    log.telegram_message_id = message_id
    log.error_message = ''
    log.delivered_at = timezone.now()
    log.save(update_fields=[
        'attempts', 'status', 'telegram_message_id', 'error_message', 'delivered_at',
    ])
    connection.last_interaction_at = timezone.now()
    connection.save(update_fields=['last_interaction_at'])


def retry_failed_deliveries(limit=50):
    logs = (
        TelegramNotificationLog.objects.select_related('connection', 'store', 'user')
        .filter(status=TelegramNotificationLog.Status.FAILED, attempts__lt=MAX_ATTEMPTS)
        .order_by('created_at')[:limit]
    )
    retried = 0
    for log in logs:
        connection = log.connection
        if connection.status != TelegramConnection.Status.ACTIVE:
            log.status = TelegramNotificationLog.Status.SKIPPED
            log.save(update_fields=['status'])
            continue
        if not preference_enabled(connection.user, connection.store, log.kind):
            log.status = TelegramNotificationLog.Status.SKIPPED
            log.save(update_fields=['status'])
            continue
        if not log.message_text:
            log.status = TelegramNotificationLog.Status.PERMANENT
            log.error_message = 'لا يوجد نص لإعادة الإرسال.'
            log.save(update_fields=['status', 'error_message'])
            continue
        _deliver_one(connection, log.kind, log.event_key, log.message_text)
        retried += 1
    return retried


def _display(obj, method_name, fallback=''):
    getter = getattr(obj, method_name, None)
    if callable(getter):
        try:
            return getter() or fallback
        except Exception:
            return fallback
    return fallback


def _when(value):
    if not value:
        return ''
    if hasattr(value, 'hour'):
        return timezone.localtime(value).strftime('%Y-%m-%d %H:%M')
    return str(value)


def _person(user):
    if not user:
        return ''
    name = (getattr(user, 'get_full_name', lambda: '')() or '').strip()
    return name or getattr(user, 'username', '') or ''


def _customer_name(obj):
    customer = getattr(obj, 'customer', None)
    if customer and getattr(customer, 'name', ''):
        return customer.name
    return (getattr(obj, 'customer_name', '') or '').strip()


def _item_lines(items, currency):
    rows = list(items or [])
    if not rows:
        return []
    lines = ['الأصناف:']
    for item in rows[:6]:
        name = getattr(item, 'product_name', '') or 'صنف'
        qty = getattr(item, 'quantity', '')
        lines.append(f'- {name} × {qty}')
    extra = len(rows) - 6
    if extra > 0:
        lines.append(f'- و{extra} أصناف أخرى')
    return lines


def _join(lines):
    return '\n'.join(line for line in lines if line)


def build_sale_message(sale):
    store = sale.store
    remaining = (getattr(sale, 'total', 0) or Decimal('0')) - (getattr(sale, 'amount_paid', 0) or Decimal('0'))
    items = []
    related = getattr(sale, 'items', None)
    if related is not None and hasattr(related, 'all'):
        items = list(related.all())
    lines = [
        'فاتورة بيع جديدة',
        f'المتجر: {store.name}',
        f'رقم الفاتورة: {sale.invoice_number}',
        f'الوقت: {_when(getattr(sale, "created_at", None))}' if getattr(sale, 'created_at', None) else '',
        f'طريقة الدفع: {_display(sale, "get_payment_method_display", getattr(sale, "payment_method", ""))}',
        f'العميل: {_customer_name(sale)}' if _customer_name(sale) else 'العميل: بدون عميل',
        f'عدد الأصناف: {len(items)}' if items else '',
        f'الخصم: {format_money(sale.discount, sale.currency)}' if getattr(sale, 'discount', None) else '',
        f'المدفوع: {format_money(getattr(sale, "amount_paid", 0), sale.currency)}',
        f'المتبقي: {format_money(remaining, sale.currency)}',
        f'الإجمالي: {format_money(sale.total, sale.currency)}',
        f'البائع: {_person(getattr(sale, "created_by", None))}' if getattr(sale, 'created_by', None) else '',
    ]
    lines.extend(_item_lines(items, sale.currency))
    return _join(lines)


def notify_sale(sale):
    if getattr(sale, '_idempotent_replay', False):
        return
    store = sale.store
    schedule_store_event(
        store, TelegramNotificationPreference.Kind.SALE, f'sale:{sale.id}', build_sale_message(sale),
    )

    remaining = (sale.total or Decimal('0')) - (sale.amount_paid or Decimal('0'))
    if remaining > 0:
        debt_text = _join([
            'تنبيه مبلغ آجل',
            f'المتجر: {store.name}',
            f'الفاتورة: {sale.invoice_number}',
            f'العميل: {_customer_name(sale)}' if _customer_name(sale) else '',
            f'الإجمالي: {format_money(sale.total, sale.currency)}',
            f'المدفوع: {format_money(sale.amount_paid, sale.currency)}',
            f'المتبقي: {format_money(remaining, sale.currency)}',
        ])
        schedule_store_event(
            store,
            TelegramNotificationPreference.Kind.RECEIVABLE,
            f'receivable:sale:{sale.id}',
            debt_text,
        )


def notify_sale_payment(sale, amount, method=''):
    store = sale.store
    remaining = (sale.total or Decimal('0')) - (sale.amount_paid or Decimal('0'))
    text = _join([
        'دفعة على فاتورة بيع',
        f'المتجر: {store.name}',
        f'الفاتورة: {sale.invoice_number}',
        f'العميل: {_customer_name(sale)}' if _customer_name(sale) else '',
        f'مبلغ الدفعة: {format_money(amount, sale.currency)}',
        f'طريقة الدفع: {method}' if method else '',
        f'المدفوع حتى الآن: {format_money(sale.amount_paid, sale.currency)}',
        f'المتبقي: {format_money(remaining, sale.currency)}',
    ])
    schedule_store_event(
        store,
        TelegramNotificationPreference.Kind.SALE_PAYMENT,
        f'sale_payment:{sale.id}:{sale.amount_paid}',
        text,
    )


def notify_sale_return(sale_return):
    sale = sale_return.sale
    store = sale.store
    text = _join([
        'مرتجع بيع',
        f'المتجر: {store.name}',
        f'الفاتورة: {sale.invoice_number}',
        f'رقم المرتجع: {sale_return.return_number}',
        f'مبلغ المرتجع: {format_money(sale_return.refund_amount, sale.currency)}',
        f'حالة الفاتورة: {_display(sale, "get_status_display", sale.status)}',
    ])
    schedule_store_event(
        store,
        TelegramNotificationPreference.Kind.SALE_RETURN,
        f'sale_return:{sale_return.id}',
        text,
    )


def notify_sale_cancel(sale):
    store = sale.store
    text = _join([
        'إلغاء فاتورة بيع',
        f'المتجر: {store.name}',
        f'الفاتورة: {sale.invoice_number}',
        f'العميل: {_customer_name(sale)}' if _customer_name(sale) else '',
        f'الإجمالي: {format_money(sale.total, sale.currency)}',
    ])
    schedule_store_event(
        store, TelegramNotificationPreference.Kind.SALE_CANCEL, f'sale_cancel:{sale.id}', text,
    )


def notify_purchase(purchase):
    if getattr(purchase, '_idempotent_replay', False):
        return
    store = purchase.store
    remaining = (purchase.total or Decimal('0')) - (purchase.amount_paid or Decimal('0'))
    items = list(purchase.items.all()) if hasattr(purchase, 'items') else []
    supplier = getattr(purchase, 'supplier', None)
    text = _join([
        'فاتورة شراء جديدة',
        f'المتجر: {store.name}',
        f'رقم الفاتورة: {purchase.invoice_number}',
        f'الوقت: {_when(getattr(purchase, "created_at", None))}' if getattr(purchase, 'created_at', None) else '',
        f'المورد: {supplier.name}' if supplier else 'المورد: بدون مورد',
        f'طريقة الدفع: {_display(purchase, "get_payment_method_display", purchase.payment_method)}',
        f'عدد الأصناف: {len(items)}' if items else '',
        f'المدفوع: {format_money(purchase.amount_paid, purchase.currency)}',
        f'المتبقي: {format_money(remaining, purchase.currency)}',
        f'الإجمالي: {format_money(purchase.total, purchase.currency)}',
        *_item_lines(items, purchase.currency),
    ])
    schedule_store_event(
        store, TelegramNotificationPreference.Kind.PURCHASE, f'purchase:{purchase.id}', text,
    )


def notify_purchase_payment(purchase, amount, method=''):
    store = purchase.store
    remaining = (purchase.total or Decimal('0')) - (purchase.amount_paid or Decimal('0'))
    supplier = getattr(purchase, 'supplier', None)
    text = _join([
        'دفعة على فاتورة شراء',
        f'المتجر: {store.name}',
        f'الفاتورة: {purchase.invoice_number}',
        f'المورد: {supplier.name}' if supplier else '',
        f'مبلغ الدفعة: {format_money(amount, purchase.currency)}',
        f'طريقة الدفع: {method}' if method else '',
        f'المتبقي: {format_money(remaining, purchase.currency)}',
    ])
    schedule_store_event(
        store,
        TelegramNotificationPreference.Kind.PURCHASE_PAYMENT,
        f'purchase_payment:{purchase.id}:{purchase.amount_paid}',
        text,
    )


def notify_purchase_cancel(purchase):
    store = purchase.store
    text = _join([
        'إلغاء فاتورة شراء',
        f'المتجر: {store.name}',
        f'الفاتورة: {purchase.invoice_number}',
        f'الإجمالي: {format_money(purchase.total, purchase.currency)}',
    ])
    schedule_store_event(
        store,
        TelegramNotificationPreference.Kind.PURCHASE_CANCEL,
        f'purchase_cancel:{purchase.id}',
        text,
    )


def notify_repair(order):
    if getattr(order, '_idempotent_replay', False):
        return
    store = order.store
    device = ' '.join(part for part in (order.device_brand, order.device_model) if part).strip() or 'جهاز'
    remaining = (order.total_cost or Decimal('0')) - (order.deposit_paid or Decimal('0'))
    text = _join([
        'سجل صيانة جديد',
        f'المتجر: {store.name}',
        f'رقم التذكرة: {order.ticket_number}',
        f'الجهاز: {device}',
        f'الحالة: {_display(order, "get_status_display", order.status)}',
        f'العميل: {_customer_name(order)}' if _customer_name(order) else '',
        f'العطل: {(order.issue_description or "")[:120]}' if getattr(order, 'issue_description', '') else '',
        f'التكلفة: {format_money(order.total_cost, order.currency)}',
        f'العربون: {format_money(order.deposit_paid, order.currency)}',
        f'المتبقي: {format_money(remaining, order.currency)}',
    ])
    schedule_store_event(
        store, TelegramNotificationPreference.Kind.REPAIR, f'repair:{order.id}', text,
    )


def notify_repair_update(order, old_status):
    store = order.store
    device = ' '.join(part for part in (order.device_brand, order.device_model) if part).strip() or 'جهاز'
    status_labels = dict(getattr(order, 'Status').choices) if hasattr(order, 'Status') else {}
    text = _join([
        'تحديث حالة صيانة',
        f'المتجر: {store.name}',
        f'رقم التذكرة: {order.ticket_number}',
        f'الجهاز: {device}',
        f'الحالة السابقة: {status_labels.get(old_status, old_status)}',
        f'الحالة الجديدة: {_display(order, "get_status_display", order.status)}',
        f'التكلفة: {format_money(order.total_cost, order.currency)}',
        f'المدفوع: {format_money(order.deposit_paid, order.currency)}',
    ])
    schedule_store_event(
        store,
        TelegramNotificationPreference.Kind.REPAIR_UPDATE,
        f'repair_update:{order.id}:{order.status}',
        text,
    )


def notify_repair_payment(order, amount, method=''):
    store = order.store
    remaining = (order.total_cost or Decimal('0')) - (order.deposit_paid or Decimal('0'))
    text = _join([
        'دفعة صيانة',
        f'المتجر: {store.name}',
        f'التذكرة: {order.ticket_number}',
        f'مبلغ الدفعة: {format_money(amount, order.currency)}',
        f'طريقة الدفع: {method}' if method else '',
        f'المدفوع: {format_money(order.deposit_paid, order.currency)}',
        f'المتبقي: {format_money(remaining, order.currency)}',
    ])
    schedule_store_event(
        store,
        TelegramNotificationPreference.Kind.REPAIR_PAYMENT,
        f'repair_payment:{order.id}:{order.deposit_paid}',
        text,
    )


def notify_expense(expense):
    if getattr(expense, '_idempotent_replay', False):
        return
    store = expense.store
    text = _join([
        'مصروف جديد',
        f'المتجر: {store.name}',
        f'العنوان: {expense.title}',
        f'التصنيف: {_display(expense, "get_category_display", expense.category)}',
        f'طريقة الدفع: {_display(expense, "get_payment_method_display", expense.payment_method)}',
        f'التاريخ: {expense.expense_date}',
        f'المبلغ: {format_money(expense.amount, expense.currency)}',
    ])
    schedule_store_event(
        store, TelegramNotificationPreference.Kind.EXPENSE, f'expense:{expense.id}', text,
    )


def notify_low_stock(product, quantity_before, quantity_after):
    threshold = product.low_stock_threshold
    if quantity_before is None or quantity_after is None:
        return
    if not (quantity_before > threshold and quantity_after <= threshold):
        return
    store = product.store
    text = _join([
        'تنبيه مخزون منخفض',
        f'المتجر: {store.name}',
        f'المنتج: {product.name}',
        f'الكمية السابقة: {quantity_before}',
        f'الكمية الحالية: {quantity_after}',
        f'حد التنبيه: {threshold}',
        'الكمية وصلت إلى حد التنبيه أو أقل.',
    ])
    schedule_store_event(
        store,
        TelegramNotificationPreference.Kind.LOW_STOCK,
        f'low_stock:{product.id}:{quantity_after}',
        text,
    )
