"""صافي بيع وربح فعلي: بعد خصم السطر وخصم الفاتورة والمرتجع، وقبل الضريبة.

تكلفة البند (`cost_price`) محفوظة بالعملة الأساسية. أسعار السطر والخصم بعملة الفاتورة
وتُحوَّل بسعر الصرف المثبّت على الفاتورة.
"""

from decimal import Decimal

from stores.currency_service import amount_in_base


def _d(value) -> Decimal:
    if value is None:
        return Decimal('0')
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _rate(sale) -> Decimal:
    rate = _d(getattr(sale, 'exchange_rate_to_base', None))
    return rate if rate > 0 else Decimal('1')


def sale_allocated_lines(sale):
    """بنود ما زالت مباعة، مع توزيع خصم الفاتورة بنسبة قيمة كل بند.

    الإيراد بالعملة الأساسية ولا يشمل الضريبة.
    """
    rate = _rate(sale)
    raw = []
    for item in sale.items.all():
        qty = _d(item.quantity)
        if qty <= 0:
            continue
        sold = qty - _d(item.quantity_returned)
        if sold <= 0:
            continue
        line_net = (_d(item.unit_price) * qty) - _d(item.discount)
        goods = line_net * (sold / qty)
        raw.append({
            'product_id': item.product_id,
            'name': item.product_name or '—',
            'sold': sold,
            'goods': goods,
            'cogs': _d(item.cost_price) * sold,
        })

    discount = _d(getattr(sale, 'discount', 0))
    if not raw:
        if discount > 0:
            loss = amount_in_base(discount, rate)
            return [{
                'product_id': None,
                'name': '—',
                'sold': Decimal('0'),
                'goods': Decimal('0'),
                'cogs': Decimal('0'),
                'revenue': -loss,
                'profit': -loss,
            }]
        return []

    goods_total = sum((line['goods'] for line in raw), Decimal('0'))
    if goods_total == 0:
        orphan = -amount_in_base(discount, rate) if discount else Decimal('0')
        lines = []
        for index, line in enumerate(raw):
            revenue = orphan if index == 0 else Decimal('0')
            orphan = Decimal('0')
            lines.append({
                **line,
                'revenue': revenue,
                'profit': revenue - line['cogs'],
            })
        return lines

    net_pay = goods_total - discount
    revenue_total = amount_in_base(net_pay, rate)
    lines = []
    running = Decimal('0')
    last = len(raw) - 1
    for index, line in enumerate(raw):
        if index == last:
            revenue = revenue_total - running
        else:
            revenue = amount_in_base(net_pay * line['goods'] / goods_total, rate)
            running += revenue
        lines.append({
            **line,
            'revenue': revenue,
            'profit': revenue - line['cogs'],
        })
    return lines


def sale_financials(sale):
    """(إيراد قبل الضريبة, تكلفة البضاعة, الربح) بالعملة الأساسية."""
    lines = sale_allocated_lines(sale)
    revenue = sum((line['revenue'] for line in lines), Decimal('0'))
    cogs = sum((line['cogs'] for line in lines), Decimal('0'))
    return revenue, cogs, revenue - cogs


def summarize_sales(queryset):
    revenue = Decimal('0')
    cogs = Decimal('0')
    for sale in queryset.prefetch_related('items'):
        rev, cost, _profit = sale_financials(sale)
        revenue += rev
        cogs += cost
    return revenue, cogs, revenue - cogs
