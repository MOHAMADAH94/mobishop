"""Label job expansion and print payload helpers."""
from __future__ import annotations

from products.barcode_validation import detect_symbology, jsbarcode_format
from products.models import Product


def expand_label_jobs(store, items: list[dict], *, max_labels: int = 500) -> list[dict]:
    """
    Expand [{product_id, quantity}] into individual label payloads.
    quantity is labels per product — not the number of products.
    """
    if not items:
        return []

    ids = []
    qty_map: dict[int, int] = {}
    for raw in items:
        pid = int(raw.get('product_id') or 0)
        qty = int(raw.get('quantity') or 0)
        if pid <= 0 or qty <= 0:
            continue
        qty = min(qty, 99)
        ids.append(pid)
        qty_map[pid] = qty_map.get(pid, 0) + qty

    products = {
        p.id: p
        for p in Product.objects.filter(store=store, id__in=ids, is_active=True)
    }
    jobs = []
    for pid, qty in qty_map.items():
        product = products.get(pid)
        if not product:
            continue
        payload = product_label_payload(product, store)
        for _ in range(qty):
            jobs.append(payload)
            if len(jobs) >= max_labels:
                return jobs
    return jobs


def product_label_payload(product: Product, store) -> dict:
    from labels.pdf import format_label_price
    from stores.currency_service import display_price

    code = (product.barcode or '').strip()
    price, currency = display_price(store, product.sell_price)
    return {
        'product_id': product.id,
        'name': product.name,
        'model': (product.sku or '') or (product.category.name if product.category_id else ''),
        'sku': product.sku or '',
        'imei': product.imei or '',
        'price': str(price),
        'price_label': format_label_price(price, currency),
        'currency': currency,
        'barcode': code,
        'barcode_text': code,
        'symbology': detect_symbology(code) if code else 'UNKNOWN',
        'jsbarcode_format': jsbarcode_format(code) if code else 'CODE128',
        'has_barcode': bool(code),
    }


def calculate_batch_totals(items: list[dict]) -> dict:
    products = 0
    labels = 0
    for raw in items:
        qty = int(raw.get('quantity') or 0)
        if int(raw.get('product_id') or 0) > 0 and qty > 0:
            products += 1
            labels += min(qty, 99)
    return {'selected_products': products, 'total_labels': labels}
