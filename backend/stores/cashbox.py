"""Cash drawer balances per store currency (computed + opening balance)."""
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.dateparse import parse_date

from expenses.models import Expense
from purchases.models import Purchase, PurchasePayment
from repairs.models import RepairOrder, RepairPayment
from sales.models import Sale, SalePayment
from stores.currency_service import (
    currency_amount_places,
    ensure_base_currency_row,
    get_base_currency,
)
from stores.models import StoreCurrency


def _q(value) -> Decimal:
    return Decimal(str(value or 0))


def parse_cashbox_date(value):
    if value in (None, ''):
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    parsed = parse_date(str(value))
    if parsed is None:
        raise ValueError('صيغة التاريخ يجب أن تكون YYYY-MM-DD.')
    return parsed


def _local_date(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        if timezone.is_aware(value):
            return timezone.localtime(value).date()
        return value.date()
    return value


def _in_range(value, date_from, date_to) -> bool:
    if date_from is None and date_to is None:
        return True
    local = _local_date(value)
    if local is None:
        return False
    if date_from and local < date_from:
        return False
    if date_to and local > date_to:
        return False
    return True


def _day_start(day):
    """بداية اليوم بتوقيت المتجر، بدون الاعتماد على جداول المناطق الزمنية في قاعدة البيانات."""
    start = datetime.combine(day, time.min)
    if timezone.is_naive(start):
        return timezone.make_aware(start, timezone.get_current_timezone())
    return start


def _apply_dates(qs, field, date_from, date_to, *, date_field=False):
    if date_field:
        if date_from:
            qs = qs.filter(**{f'{field}__gte': date_from})
        if date_to:
            qs = qs.filter(**{f'{field}__lte': date_to})
        return qs
    # فلتر __date على MariaDB يحتاج جداول المناطق الزمنية، وإلا ترجع النتيجة فارغة.
    if date_from:
        qs = qs.filter(**{f'{field}__gte': _day_start(date_from)})
    if date_to:
        qs = qs.filter(**{f'{field}__lt': _day_start(date_to + timedelta(days=1))})
    return qs


def _payment_methods_for_currency(store, code, date_from=None, date_to=None):
    method_totals = {}
    payment_rows = _apply_dates(
        SalePayment.objects.filter(store=store, sale__currency=code).exclude(
            sale__status=Sale.Status.CANCELLED,
        ),
        'created_at',
        date_from,
        date_to,
    )
    for row in payment_rows.values('method').annotate(t=Coalesce(Sum('amount'), Decimal('0'))):
        method_totals[row['method']] = _q(row['t'])

    legacy_sales = _apply_dates(
        Sale.objects.filter(store=store, currency=code).exclude(
            status=Sale.Status.CANCELLED,
        ).exclude(
            id__in=SalePayment.objects.filter(store=store, sale__currency=code).values_list('sale_id', flat=True),
        ),
        'created_at',
        date_from,
        date_to,
    )
    for sale in legacy_sales.only('payment_method', 'amount_paid'):
        key = sale.payment_method
        if key == Sale.PaymentMethod.PARTIAL:
            key = SalePayment.Method.CASH
        method_totals[key] = method_totals.get(key, Decimal('0')) + _q(sale.amount_paid)

    labels = dict(SalePayment.Method.choices)
    labels[Sale.PaymentMethod.PARTIAL] = 'آجل / جزئي'
    places = currency_amount_places(code)
    return [
        {
            'method': method,
            'label': labels.get(method, method),
            'total': str(total.quantize(places)),
            'currency': code,
        }
        for method, total in sorted(method_totals.items(), key=lambda item: -item[1])
        if total > 0
    ]


def _cash_paid_on_sale(sale) -> Decimal:
    payments = list(sale.payments.all())
    if payments:
        return sum((_q(p.amount) for p in payments if p.method == SalePayment.Method.CASH), Decimal('0'))
    if sale.payment_method == Sale.PaymentMethod.CASH:
        return _q(sale.amount_paid)
    return Decimal('0')


def _amount_paid_at(sale, when) -> Decimal:
    payments = list(sale.payments.all())
    if not payments:
        return _q(sale.amount_paid)
    later = sum((_q(p.amount) for p in payments if p.created_at > when), Decimal('0'))
    paid = _q(sale.amount_paid) - later
    return paid if paid > 0 else Decimal('0')


def _cash_refund_events(sale):
    """Cash refund events in return order, after unpaid debt absorbs its share."""
    cash_paid = _cash_paid_on_sale(sale)
    if cash_paid <= 0:
        return []

    events = []
    refunded = Decimal('0')
    returned_before = Decimal('0')
    returns = sorted(sale.returns.all(), key=lambda row: (row.created_at, row.id))
    for sale_return in returns:
        refund = _q(sale_return.refund_amount)
        paid_then = _amount_paid_at(sale, sale_return.created_at)
        outstanding_before = max(Decimal('0'), _q(sale.total) - paid_then - returned_before)
        outstanding_after = max(Decimal('0'), _q(sale.total) - paid_then - returned_before - refund)
        debt_reduction = outstanding_before - outstanding_after
        cash_due = refund - debt_reduction
        if cash_due < 0:
            cash_due = Decimal('0')
        room = cash_paid - refunded
        cash_refund = min(cash_due, room) if room > 0 else Decimal('0')
        refunded += cash_refund
        returned_before += refund
        if cash_refund > 0:
            events.append((sale_return.created_at, cash_refund))

    if sale.status == Sale.Status.CANCELLED and returns:
        remaining = cash_paid - refunded
        if remaining > 0:
            events.append((sale.updated_at, remaining))
    return events


def _cash_refunds_for_sale(sale, date_from=None, date_to=None) -> Decimal:
    """Cash that left the drawer for returns, after unpaid debt absorbs its share."""
    return sum(
        (amount for when, amount in _cash_refund_events(sale) if _in_range(when, date_from, date_to)),
        Decimal('0'),
    )


def _purchase_cash_out(store, code, date_from=None, date_to=None) -> Decimal:
    total = Decimal('0')
    purchases = (
        Purchase.objects.filter(store=store, currency=code)
        .exclude(status=Purchase.Status.CANCELLED)
        .prefetch_related('payments')
    )
    for purchase in purchases:
        payments = list(purchase.payments.all())
        paid_later = sum((_q(p.amount) for p in payments), Decimal('0'))
        initial = _q(purchase.amount_paid) - paid_later
        if initial < 0:
            initial = Decimal('0')
        if not payments:
            # فاتورة نقدية كاملة، أو دفعة جزئية أولى بلا صف دفعة. الشاشة تسجّل الجزئي نقداً.
            if (
                purchase.payment_method in (Purchase.PaymentMethod.CASH, Purchase.PaymentMethod.PARTIAL)
                and _in_range(purchase.created_at, date_from, date_to)
            ):
                total += _q(purchase.amount_paid)
            continue
        # وجود دفعات لاحقة يعني أن الأول كان جزئياً، والدفعة الأولى نقدية في هذا النظام.
        if _in_range(purchase.created_at, date_from, date_to):
            total += initial
        total += sum(
            (
                _q(p.amount)
                for p in payments
                if p.method == PurchasePayment.Method.CASH and _in_range(p.created_at, date_from, date_to)
            ),
            Decimal('0'),
        )
    return total


def _currency_movements(store, code, date_from=None, date_to=None):
    cancelled_without_return = Sale.objects.filter(
        store=store,
        status=Sale.Status.CANCELLED,
        returns__isnull=True,
    ).values_list('id', flat=True)

    cash_sale_payments = _apply_dates(
        SalePayment.objects.filter(
            store=store,
            method=SalePayment.Method.CASH,
            sale__currency=code,
        ).exclude(sale_id__in=cancelled_without_return),
        'created_at',
        date_from,
        date_to,
    ).aggregate(t=Coalesce(Sum('amount'), Decimal('0')))['t']

    sales_with_payments = SalePayment.objects.filter(
        store=store, sale__currency=code,
    ).values_list('sale_id', flat=True).distinct()
    cash_sales = _apply_dates(
        Sale.objects.filter(
            store=store,
            currency=code,
            payment_method=Sale.PaymentMethod.CASH,
        ).exclude(id__in=cancelled_without_return).exclude(
            id__in=sales_with_payments,
        ),
        'created_at',
        date_from,
        date_to,
    ).aggregate(t=Coalesce(Sum('amount_paid'), Decimal('0')))['t']

    repair_deposit_extra = Decimal('0')
    for order in RepairOrder.objects.filter(store=store, currency=code).exclude(
        status=RepairOrder.Status.CANCELLED,
    ).only('deposit_paid', 'id', 'received_at'):
        if not _in_range(order.received_at, date_from, date_to):
            continue
        paid_via_payments = RepairPayment.objects.filter(repair=order).aggregate(
            t=Coalesce(Sum('amount'), Decimal('0')),
        )['t']
        extra = _q(order.deposit_paid) - _q(paid_via_payments)
        if extra > 0:
            repair_deposit_extra += extra

    cash_repair_payments = _apply_dates(
        RepairPayment.objects.filter(
            store=store,
            method=RepairPayment.Method.CASH,
            repair__currency=code,
        ).exclude(repair__status=RepairOrder.Status.CANCELLED),
        'created_at',
        date_from,
        date_to,
    ).aggregate(t=Coalesce(Sum('amount'), Decimal('0')))['t']

    cash_in = (
        _q(cash_sales)
        + _q(cash_sale_payments)
        + repair_deposit_extra
        + _q(cash_repair_payments)
    )

    cash_refunds = Decimal('0')
    returned_sales = (
        Sale.objects.filter(store=store, currency=code, returns__isnull=False)
        .prefetch_related('payments', 'returns')
        .distinct()
    )
    for sale in returned_sales:
        cash_refunds += _cash_refunds_for_sale(sale, date_from, date_to)

    cash_expenses = _apply_dates(
        Expense.objects.filter(
            store=store,
            currency=code,
            payment_method=Expense.PaymentMethod.CASH,
            is_active=True,
        ),
        'expense_date',
        date_from,
        date_to,
        date_field=True,
    ).aggregate(t=Coalesce(Sum('amount'), Decimal('0')))['t']

    cash_purchases = _purchase_cash_out(store, code, date_from, date_to)
    cash_out = _q(cash_expenses) + cash_purchases + cash_refunds
    return {
        'cash_sales': _q(cash_sales),
        'cash_sale_payments': _q(cash_sale_payments),
        'repair_cash': repair_deposit_extra + _q(cash_repair_payments),
        'expenses': _q(cash_expenses),
        'purchases': cash_purchases,
        'refunds': cash_refunds,
        'cash_in': cash_in,
        'cash_out': cash_out,
    }


def compute_cashbox(store, date_from=None, date_to=None):
    date_from = parse_cashbox_date(date_from)
    date_to = parse_cashbox_date(date_to)
    if date_from and date_to and date_from > date_to:
        raise ValueError('تاريخ البداية يجب أن يكون قبل تاريخ النهاية أو مساوياً له.')
    ensure_base_currency_row(store)
    base = get_base_currency(store)
    rows = StoreCurrency.objects.filter(store=store, is_active=True).order_by('code')
    result = []

    ranged = date_from is not None or date_to is not None

    for row in rows:
        code = row.code
        stored_opening = _q(row.opening_cash_balance)
        opening = stored_opening
        if date_from:
            before = _currency_movements(store, code, date_to=date_from - timedelta(days=1))
            opening = stored_opening + before['cash_in'] - before['cash_out']

        moved = _currency_movements(store, code, date_from, date_to)
        cash_in = moved['cash_in']
        cash_out = moved['cash_out']
        balance = opening + cash_in - cash_out

        result.append({
            'code': code,
            'is_base': code == base,
            'opening': str(opening),
            'cash_in': str(cash_in),
            'cash_out': str(cash_out),
            'balance': str(balance),
            'breakdown': {
                'cash_sales': str(moved['cash_sales']),
                'cash_sale_payments': str(moved['cash_sale_payments']),
                'repair_cash': str(moved['repair_cash']),
                'expenses': str(moved['expenses']),
                'purchases': str(moved['purchases']),
                'refunds': str(moved['refunds']),
            },
            'payment_methods': _payment_methods_for_currency(store, code, date_from, date_to),
        })

    return {
        'base_currency': base,
        'currencies': result,
        'date_from': date_from.isoformat() if date_from else None,
        'date_to': date_to.isoformat() if date_to else None,
        'ranged': ranged,
    }


def set_opening_cash_balance(store, code: str, amount) -> StoreCurrency:
    from stores.currencies import normalize_currency

    code = normalize_currency(code)
    row = StoreCurrency.objects.filter(store=store, code=code).first()
    if not row:
        raise ValueError(f'العملة {code} غير مفعّلة في المتجر.')
    row.opening_cash_balance = _q(amount)
    row.save(update_fields=['opening_cash_balance', 'updated_at'])
    return row
