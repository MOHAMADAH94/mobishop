"""إيراد وربح الصيانة عند التسليم فقط، بالعملة الأساسية.

العربون دفعة مقدّمة وليس إيراداً إلا بعد التسليم (يُحتسب حينها ضمن إجمالي التذكرة).
التذاكر الملغاة لا تدخل في الإيراد ولا في العربون.
"""

from decimal import Decimal

from django.db.models import Sum
from django.db.models.functions import Coalesce

from repairs.models import RepairOrder, RepairPayment
from stores.currency_service import amount_in_base


def _d(value) -> Decimal:
    if value is None:
        return Decimal('0')
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def delivered_repair_totals(store, start, end):
    """(إيراد, تكلفة القطع, أجرة اليد) للتذاكر المسلّمة في الفترة."""
    revenue = Decimal('0')
    parts = Decimal('0')
    labor = Decimal('0')
    orders = RepairOrder.objects.filter(
        store=store,
        status=RepairOrder.Status.DELIVERED,
        completed_at__gte=start,
        completed_at__lt=end,
    ).only('labor_cost', 'parts_cost', 'exchange_rate_to_base')
    for order in orders:
        rate = order.exchange_rate_to_base
        labor_base = amount_in_base(order.labor_cost, rate)
        parts_base = amount_in_base(order.parts_cost, rate)
        labor += labor_base
        parts += parts_base
        revenue += labor_base + parts_base
    return revenue, parts, labor


def repair_deposits_for_period(store, start, end):
    """عربونات الفترة: دفعات مسجّلة بتاريخها + عربون أولي غير مغطى بدفعة."""
    total = Decimal('0')
    payments = RepairPayment.objects.filter(
        store=store,
        created_at__gte=start,
        created_at__lt=end,
    ).exclude(
        repair__status=RepairOrder.Status.CANCELLED,
    ).select_related('repair')
    for payment in payments:
        total += amount_in_base(payment.amount, payment.repair.exchange_rate_to_base)

    orders = RepairOrder.objects.filter(
        store=store,
        received_at__gte=start,
        received_at__lt=end,
    ).exclude(
        status=RepairOrder.Status.CANCELLED,
    ).annotate(
        paid_via_payments=Coalesce(Sum('payments__amount'), Decimal('0')),
    )
    for order in orders:
        extra = _d(order.deposit_paid) - _d(order.paid_via_payments)
        if extra > 0:
            total += amount_in_base(extra, order.exchange_rate_to_base)
    return total
