"""Generate thermal-sized label PDFs (one label per page, mm page size)."""
from __future__ import annotations

import io
import os
from decimal import Decimal, InvalidOperation

from reportlab.graphics.barcode import createBarcodeDrawing
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
except ImportError:  # pragma: no cover
    arabic_reshaper = None
    get_display = None

_FONT_CACHE: str | None = None


def _ar(text: str) -> str:
    """Reshape Arabic for correct glyph joining + RTL order in PDF."""
    text = (text or '').strip()
    if not text:
        return ''
    if arabic_reshaper and get_display:
        try:
            return get_display(arabic_reshaper.reshape(text))
        except Exception:
            return text
    return text


def _has_arabic(text: str) -> bool:
    return any('\u0600' <= ch <= '\u06FF' for ch in (text or ''))


def _font_name() -> str:
    """Prefer fonts with solid Arabic coverage on Windows + Linux hosting."""
    global _FONT_CACHE
    if _FONT_CACHE:
        return _FONT_CACHE

    candidates = (
        ('NotoNaskhArabic', '/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf'),
        ('NotoSansArabic', '/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf'),
        ('Amiri', '/usr/share/fonts/truetype/amiri/Amiri-Regular.ttf'),
        ('DejaVuSans', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),
        ('Tahoma', 'C:/Windows/Fonts/tahoma.ttf'),
        ('Arial', 'C:/Windows/Fonts/arial.ttf'),
        ('SegoeUI', 'C:/Windows/Fonts/segoeui.ttf'),
        ('NotoNaskhArabicWin', 'C:/Windows/Fonts/NotoNaskhArabic-Regular.ttf'),
    )
    for name, path in candidates:
        if not os.path.isfile(path):
            continue
        try:
            pdfmetrics.registerFont(TTFont(name, path))
            _FONT_CACHE = name
            return name
        except Exception:
            continue
    _FONT_CACHE = 'Helvetica'
    return _FONT_CACHE


def format_label_price(price, currency: str | None = None) -> str:
    """Compact price for narrow thermal labels — never emits long trailing zeros."""
    try:
        d = Decimal(str(price)).quantize(Decimal('0.01'))
        if d == d.to_integral():
            amount = str(int(d))
        else:
            amount = format(d.normalize(), 'f').rstrip('0').rstrip('.')
            if '.' in amount:
                # keep up to 2 decimals for money look
                whole, frac = amount.split('.', 1)
                amount = f'{whole}.{frac[:2]}'
    except (InvalidOperation, ValueError, TypeError):
        amount = str(price or '').strip() or '0'
    cur = (currency or '').strip().upper()
    if not cur:
        return amount
    # Short symbols when possible to avoid clipping on 40mm stock
    symbols = {'USD': '$', 'EUR': '€', 'GBP': '£', 'IQD': 'د.ع', 'SYP': 'ل.س'}
    if cur in symbols:
        return f'{symbols[cur]}{amount}'
    return f'{amount} {cur}'


def build_labels_pdf(
    jobs: list[dict],
    *,
    width_mm: Decimal | float,
    height_mm: Decimal | float,
    fields: list[str],
    margin_mm: Decimal | float = 1,
    offset_x_mm: Decimal | float = 0,
    offset_y_mm: Decimal | float = 0,
    rotate_deg: int = 0,
) -> bytes:
    page_w = float(width_mm) * mm
    page_h = float(height_mm) * mm
    rotate = int(rotate_deg or 0)
    if rotate not in (0, 90, 270):
        rotate = 0

    if rotate in (90, 270):
        draw_w, draw_h = page_h, page_w
    else:
        draw_w, draw_h = page_w, page_h

    requested = float(margin_mm) * mm
    margin = max(0.7 * mm, min(requested if requested > 0 else 1 * mm, draw_h * 0.07))
    ox = float(offset_x_mm) * mm
    oy = float(offset_y_mm) * mm
    font = _font_name()

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(page_w, page_h))

    for job in jobs:
        c.saveState()
        if rotate == 90:
            c.translate(page_w, 0)
            c.rotate(90)
        elif rotate == 270:
            c.translate(0, page_h)
            c.rotate(-90)
        _draw_label(
            c,
            job,
            page_w=draw_w,
            page_h=draw_h,
            margin=margin,
            ox=ox,
            oy=oy,
            fields=fields,
            font=font,
        )
        c.restoreState()
        c.showPage()

    c.save()
    return buf.getvalue()


def _draw_label(c, job, *, page_w, page_h, margin, ox, oy, fields, font):
    c.setFillColorRGB(1, 1, 1)
    c.rect(0, 0, page_w, page_h, fill=1, stroke=0)
    c.setFillColorRGB(0, 0, 0)

    x0 = margin + ox
    y = page_h - margin - oy
    usable_w = max(12, page_w - 2 * margin - abs(ox))
    # Larger type on small thermal stickers (Arabic needs more optical size)
    line = max(8, min(13, page_h / 6.5))
    gap = 1.4

    def text_line(value: str, size: float, *, ltr: bool = False, prefer_shrink: bool = False):
        nonlocal y
        raw = (value or '').strip()
        if not raw:
            return
        use_ar = (not ltr) and _has_arabic(raw)
        display = _ar(raw) if use_ar else raw
        draw_size = size
        c.setFont(font, draw_size)

        if prefer_shrink or ltr:
            # Shrink font before clipping — keeps full currency codes like USD
            while c.stringWidth(display, font, draw_size) > usable_w and draw_size > 6:
                draw_size -= 0.4
                c.setFont(font, draw_size)
            if c.stringWidth(display, font, draw_size) > usable_w:
                # last resort: trim middle of LTR strings only
                while c.stringWidth(display, font, draw_size) > usable_w and len(display) > 4:
                    display = display[:-1]
        else:
            # Arabic: trim original then re-reshape (never cut reshaped glyphs blindly)
            src = raw
            while c.stringWidth(display, font, draw_size) > usable_w and len(src) > 4:
                src = src[:-1].rstrip()
                display = _ar(src)
            # If still too wide, shrink a bit
            while c.stringWidth(display, font, draw_size) > usable_w and draw_size > 6.5:
                draw_size -= 0.4
                c.setFont(font, draw_size)

        c.setFont(font, draw_size)
        baseline = y - draw_size
        if ltr:
            c.drawCentredString(page_w / 2, baseline, display)
        else:
            c.drawRightString(page_w - margin - ox, baseline, display)
        y -= draw_size + gap

    if 'name' in fields:
        text_line(job.get('name') or '', line * 1.15)
    if 'model' in fields and job.get('model'):
        text_line(str(job.get('model')), line * 0.85)
    if 'sku' in fields and job.get('sku') and 'model' not in fields:
        text_line(f"SKU: {job.get('sku')}", line * 0.8, ltr=True, prefer_shrink=True)
    if 'imei' in fields and job.get('imei'):
        text_line(f"IMEI: {job.get('imei')}", line * 0.75, ltr=True, prefer_shrink=True)
    if 'price' in fields and job.get('price') is not None:
        price_txt = (job.get('price_label') or '').strip() or format_label_price(
            job.get('price'), job.get('currency'),
        )
        size = line * (1.45 if set(fields) <= {'name', 'price', 'barcode', 'barcode_text'} else 1.2)
        text_line(price_txt, size, ltr=True, prefer_shrink=True)

    code = (job.get('barcode') or '').strip()
    if code and ('barcode' in fields or 'barcode_text' in fields):
        text_reserve = 8 if 'barcode_text' in fields else 2
        available = max(14, y - margin - oy - text_reserve)
        # Scannable barcode — taller bars on 40×30 die-cut
        barcode_h = min(available * 0.85, page_h * 0.42, 28)
        barcode_h = max(16, barcode_h)
        try:
            fmt = job.get('jsbarcode_format') or 'CODE128'
            rl_fmt = {
                'EAN13': 'EAN13',
                'UPC': 'UPCA',
                'CODE128': 'Code128',
            }.get(fmt, 'Code128')
            drawing = createBarcodeDrawing(
                rl_fmt,
                value=code,
                barWidth=1.05,
                barHeight=barcode_h,
                humanReadable=False,
                quiet=True,
            )
            bw = float(drawing.width)
            max_w = usable_w * 0.98
            scale = min(1.0, max_w / bw) if bw else 1.0
            # Prefer readable bar thickness: if forced very small, bump height a bit
            if scale < 0.55:
                scale = max(0.55, scale)
            drawing_w = bw * scale
            bx = x0 + (usable_w - drawing_w) / 2
            by = margin + oy + (7 if 'barcode_text' in fields else 2)
            c.saveState()
            c.translate(bx, by)
            c.scale(scale, scale)
            drawing.drawOn(c, 0, 0)
            c.restoreState()
            if 'barcode_text' in fields:
                c.setFont(font, max(6.5, line * 0.7))
                c.drawCentredString(page_w / 2, by - 7, code)
        except Exception:
            c.setFont(font, max(6.5, line * 0.7))
            c.drawCentredString(page_w / 2, margin + 3, code)
