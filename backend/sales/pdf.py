import io
import os
from functools import lru_cache

from django.http import HttpResponse
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# ألوان التطبيق (موبي شوب — brand blue)
COLOR_PRIMARY = colors.HexColor('#2563eb')
COLOR_PRIMARY_DARK = colors.HexColor('#1e40af')
COLOR_PRIMARY_SOFT = colors.HexColor('#dbeafe')
COLOR_ACCENT = colors.HexColor('#3b82f6')
COLOR_TEXT = colors.HexColor('#0f172a')
COLOR_MUTED = colors.HexColor('#64748b')
COLOR_BORDER = colors.HexColor('#e2e8f0')
COLOR_ROW_ALT = colors.HexColor('#f8fafc')
COLOR_BG_SOFT = colors.HexColor('#eff6ff')
COLOR_WHITE = colors.white
COLOR_SUCCESS = colors.HexColor('#059669')
COLOR_DANGER = colors.HexColor('#dc2626')

_FONT = 'Helvetica'
_BOLD = 'Helvetica-Bold'
_READY = False
_FONTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fonts')
_ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'assets')
_LOGO_PATH = os.path.join(_ASSETS_DIR, 'mobishop-logo.png')


def _register_fonts():
    global _FONT, _BOLD, _READY
    if _READY:
        return

    candidates = [
        (os.path.join(_FONTS_DIR, 'NotoSansArabic-Regular.ttf'), 'ArRegular'),
        (os.path.join(_FONTS_DIR, 'NotoSansArabic-Bold.ttf'), 'ArBold'),
        (os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', 'arial.ttf'), 'ArRegular'),
        (os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', 'arialbd.ttf'), 'ArBold'),
        (os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', 'tahoma.ttf'), 'ArRegular'),
        (os.path.join(os.environ.get('WINDIR', r'C:\Windows'), 'Fonts', 'tahomabd.ttf'), 'ArBold'),
        ('/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf', 'ArRegular'),
        ('/usr/share/fonts/google-noto/NotoSansArabic-Regular.ttf', 'ArRegular'),
    ]

    registered = set()
    for path, name in candidates:
        if name in registered or not os.path.exists(path):
            continue
        try:
            pdfmetrics.registerFont(TTFont(name, path))
            registered.add(name)
        except Exception:
            pass

    if 'ArRegular' in pdfmetrics.getRegisteredFontNames():
        _FONT = 'ArRegular'
        _BOLD = 'ArBold' if 'ArBold' in pdfmetrics.getRegisteredFontNames() else 'ArRegular'
    _READY = True


def _xml_escape(text):
    return (
        str(text)
        .replace('&', '&amp;')
        .replace('<', '&lt;')
        .replace('>', '&gt;')
    )


def _reshape(text):
    if not text:
        return ''
    s = str(text)
    try:
        import arabic_reshaper
        from bidi.algorithm import get_display
        return get_display(arabic_reshaper.reshape(s))
    except ImportError:
        return s


def _latin_fallback_font(style):
    name = getattr(style, 'fontName', '') or ''
    if 'Bold' in name or name == _BOLD:
        return 'Helvetica-Bold'
    return 'Helvetica'


def _style_color(style):
    color = getattr(style, 'textColor', None)
    hexval = getattr(color, 'hexval', None)
    if not hexval:
        return ''
    raw = hexval() if callable(hexval) else str(hexval)
    raw = raw.replace('0x', '').replace('0X', '')
    return f'#{raw}' if len(raw) == 6 else ''


def _glyph_in_font(font_name, ch):
    """Arabic subset fonts omit $, € and Latin letters; those must use a fallback."""
    if not ch or ch.isspace():
        return True
    try:
        font = pdfmetrics.getFont(font_name)
    except Exception:
        return True
    face = getattr(font, 'face', None)
    widths = getattr(face, 'charWidths', None) if face else None
    if not widths:
        return True
    return bool(widths.get(ord(ch)))


def _markup_text(visual, style):
    if not visual:
        return ''
    font_name = getattr(style, 'fontName', _FONT) or _FONT
    latin = _latin_fallback_font(style)
    color = _style_color(style)
    color_attr = f' color="{color}"' if color else ''
    parts = []
    buf = []
    missing = None

    def flush():
        if not buf or missing is None:
            buf.clear()
            return
        text = _xml_escape(''.join(buf))
        if missing:
            parts.append(f'<font name="{latin}"{color_attr}>{text}</font>')
        else:
            parts.append(text)
        buf.clear()

    for ch in visual:
        miss = not _glyph_in_font(font_name, ch)
        if missing is None:
            missing = miss
        elif miss != missing:
            flush()
            missing = miss
        buf.append(ch)
    flush()
    return ''.join(parts)


def _p(text, style):
    """Plain text → reshape, then draw missing symbols with a Latin font."""
    return Paragraph(_markup_text(_reshape(text), style), style)


def _product_label_paragraph(product_name, style, *, imei='', sku=''):
    """Reshape/escape product name only; keep HTML tags for IMEI/SKU intact."""
    name_html = _xml_escape(_reshape(product_name or ''))
    if imei:
        meta = _xml_escape(f'IMEI: {imei}')
        markup = f'{name_html}<br/><font size="7" color="#64748b">{meta}</font>'
    elif sku:
        meta = _xml_escape(f'SKU: {sku}')
        markup = f'{name_html}<br/><font size="7" color="#64748b">{meta}</font>'
    else:
        markup = name_html
    return Paragraph(markup, style)


def _money(amount, currency='USD'):
    """تنسيق مبلغ: منزلتان على الأقل، وحتى 4 عند الحاجة (أسعار البيع)."""
    sym = '$' if currency == 'USD' else currency
    try:
        from decimal import Decimal, ROUND_HALF_UP

        code = (currency or 'USD').upper()
        if code in {'SYP', 'LBP', 'IQD'}:
            q = Decimal(str(amount)).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
            sign = '-' if q < 0 else ''
            return f'{sym} {sign}{int(abs(q)):,}'

        q = Decimal(str(amount)).quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP)
        sign = '-' if q < 0 else ''
        q = abs(q)
        text = format(q, 'f')
        whole, _, frac = text.partition('.')
        frac = (frac or '').rstrip('0')
        if len(frac) < 2:
            frac = frac.ljust(2, '0')
        return f'{sym} {sign}{int(whole):,}.{frac}'
    except Exception:
        return f'{sym} {float(amount):,.2f}'


@lru_cache(maxsize=4)
def _watermark_reader(path: str, opacity: float = 0.10):
    """شعار شفاف للاستخدام كخلفية (watermark)."""
    if not path or not os.path.exists(path):
        return None
    try:
        from PIL import Image as PILImage

        img = PILImage.open(path).convert('RGBA')
        alpha = img.split()[3]
        alpha = alpha.point(lambda p: int(p * opacity))
        img.putalpha(alpha)
        buf = io.BytesIO()
        img.save(buf, format='PNG')
        buf.seek(0)
        return ImageReader(buf)
    except Exception:
        try:
            return ImageReader(path)
        except Exception:
            return None


def _resolve_logo_path(store=None):
    """شعار المتجر إن وُجد، وإلا شعار موبي شوب."""
    if store is not None:
        logo = getattr(store, 'logo', None)
        if logo:
            try:
                path = logo.path
                if path and os.path.exists(path):
                    return path
            except Exception:
                pass
    if os.path.exists(_LOGO_PATH):
        return _LOGO_PATH
    # fallback: frontend public during local dev
    root = os.path.abspath(os.path.join(_ASSETS_DIR, '..', '..', '..'))
    alt = os.path.join(root, 'frontend', 'public', 'favicon.png')
    return alt if os.path.exists(alt) else None


def _draw_page_chrome(canvas, doc, store_name=''):
    """خلفية شفافة + شريط علوي/سفلي بألوان العلامة."""
    canvas.saveState()
    page_w, page_h = A4

    # شريط علوي متدرج اللون (شريطين متراكبين ليعطي إحساس التدرّج)
    canvas.setFillColor(COLOR_PRIMARY_DARK)
    canvas.rect(0, page_h - 8 * mm, page_w, 8 * mm, fill=1, stroke=0)
    canvas.setFillColor(COLOR_PRIMARY)
    canvas.rect(0, page_h - 5.5 * mm, page_w, 5.5 * mm, fill=1, stroke=0)

    # watermark — شعار موبي شوب شفاف في وسط الصفحة
    wm = _watermark_reader(_LOGO_PATH if os.path.exists(_LOGO_PATH) else '', 0.09)
    if wm is None and os.path.exists(_LOGO_PATH):
        wm = _watermark_reader(_LOGO_PATH, 0.09)
    if wm is not None:
        size = 95 * mm
        x = (page_w - size) / 2
        y = (page_h - size) / 2 - 5 * mm
        try:
            canvas.drawImage(wm, x, y, width=size, height=size, mask='auto', preserveAspectRatio=True)
        except Exception:
            pass

    # شريط سفلي
    canvas.setFillColor(COLOR_PRIMARY)
    canvas.rect(0, 0, page_w, 10 * mm, fill=1, stroke=0)
    canvas.setFillColor(COLOR_WHITE)
    canvas.setFont(_FONT if _FONT != 'Helvetica' else 'Helvetica', 8)
    footer = _reshape('موبي شوب  ·  MobiShop')
    canvas.drawCentredString(page_w / 2, 3.8 * mm, footer)

    canvas.restoreState()


def _styles():
    return {
        'store': ParagraphStyle(
            'InvStore', fontName=_BOLD, fontSize=16, textColor=COLOR_PRIMARY_DARK,
            alignment=TA_RIGHT, leading=22,
        ),
        'badge': ParagraphStyle(
            'InvBadge', fontName=_BOLD, fontSize=11, textColor=COLOR_WHITE,
            alignment=TA_CENTER, leading=14,
        ),
        'label': ParagraphStyle(
            'InvLabel', fontName=_FONT, fontSize=8, textColor=COLOR_MUTED,
            alignment=TA_RIGHT, leading=11,
        ),
        'value': ParagraphStyle(
            'InvValue', fontName=_BOLD, fontSize=10, textColor=COLOR_TEXT,
            alignment=TA_RIGHT, leading=13,
        ),
        'meta': ParagraphStyle(
            'InvMeta', fontName=_FONT, fontSize=9, textColor=COLOR_TEXT,
            alignment=TA_RIGHT, leading=13,
        ),
        'cell': ParagraphStyle(
            'InvCell', fontName=_FONT, fontSize=9, textColor=COLOR_TEXT,
            alignment=TA_CENTER, leading=12,
        ),
        'cell_name': ParagraphStyle(
            'InvCellName', fontName=_FONT, fontSize=9, textColor=COLOR_TEXT,
            alignment=TA_RIGHT, leading=12,
        ),
        'cell_hdr': ParagraphStyle(
            'InvCellH', fontName=_BOLD, fontSize=9, textColor=COLOR_WHITE,
            alignment=TA_CENTER, leading=12,
        ),
        'total_label': ParagraphStyle(
            'InvTotL', fontName=_FONT, fontSize=9, textColor=COLOR_MUTED,
            alignment=TA_RIGHT, leading=12,
        ),
        'total_val': ParagraphStyle(
            'InvTotV', fontName=_BOLD, fontSize=9, textColor=COLOR_TEXT,
            alignment=TA_LEFT, leading=12,
        ),
        'grand_label': ParagraphStyle(
            'InvGrandL', fontName=_BOLD, fontSize=11, textColor=COLOR_WHITE,
            alignment=TA_RIGHT, leading=14,
        ),
        'grand_val': ParagraphStyle(
            'InvGrandV', fontName=_BOLD, fontSize=11, textColor=COLOR_WHITE,
            alignment=TA_LEFT, leading=14,
        ),
        'footer': ParagraphStyle(
            'InvFooter', fontName=_FONT, fontSize=8, textColor=COLOR_MUTED,
            alignment=TA_CENTER, leading=11,
        ),
        'section': ParagraphStyle(
            'InvSec', fontName=_BOLD, fontSize=10, textColor=COLOR_PRIMARY,
            alignment=TA_RIGHT, leading=13,
        ),
    }


def generate_invoice_pdf(sale):
    _register_fonts()
    buffer = io.BytesIO()
    store = sale.store
    currency = sale.currency or store.currency or 'USD'
    styles = _styles()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=14 * mm,
        leftMargin=14 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )

    method_labels = {
        'cash': 'نقدي',
        'electronic': 'إلكتروني',
        'partial': 'جزئي',
        'card': 'إلكتروني',
    }
    method = method_labels.get(sale.payment_method, sale.payment_method)
    due = max(sale.total - sale.total_returned - sale.amount_paid, 0)

    elements = []

    # —— رأس الفاتورة: شعار + اسم المتجر + شارة ——
    logo_path = _resolve_logo_path(store)
    logo_cell = ''
    if logo_path and os.path.exists(logo_path):
        try:
            from reportlab.platypus import Image as RLImage
            logo_cell = RLImage(logo_path, width=16 * mm, height=16 * mm, kind='proportional')
        except Exception:
            logo_cell = ''

    title_block = [
        _p(store.name, styles['store']),
        Spacer(1, 2),
        _p('فاتورة مبيعات', styles['section']),
    ]
    if store.phone:
        title_block.append(_p(store.phone, styles['label']))
    if store.address:
        title_block.append(_p(store.address[:80], styles['label']))

    badge_data = [[_p('فاتورة', styles['badge'])]]
    badge = Table(badge_data, colWidths=[28 * mm])
    badge.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COLOR_PRIMARY),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))

    header_row = [[logo_cell, title_block, badge]]
    header_table = Table(header_row, colWidths=[20 * mm, 110 * mm, 32 * mm])
    header_table.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ALIGN', (0, 0), (0, 0), 'CENTER'),
        ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
        ('ALIGN', (2, 0), (2, 0), 'CENTER'),
        ('LEFTPADDING', (0, 0), (-1, -1), 2),
        ('RIGHTPADDING', (0, 0), (-1, -1), 2),
        ('TOPPADDING', (0, 0), (-1, -1), 0),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 0),
    ]))
    elements.append(header_table)
    elements.append(Spacer(1, 4))
    elements.append(HRFlowable(width='100%', thickness=2, color=COLOR_PRIMARY, spaceBefore=2, spaceAfter=8))

    # —— بطاقة معلومات الفاتورة ——
    info_left = [
        [_p('رقم الفاتورة', styles['label']), _p(sale.invoice_number, styles['value'])],
        [_p('التاريخ', styles['label']), _p(sale.created_at.strftime('%Y-%m-%d  %H:%M'), styles['value'])],
        [_p('العملة', styles['label']), _p(currency, styles['value'])],
        [_p('طريقة الدفع', styles['label']), _p(method, styles['value'])],
    ]
    if sale.created_by_id:
        cashier = ''
        try:
            u = sale.created_by
            cashier = (u.get_full_name() or u.username) if u else ''
        except Exception:
            cashier = ''
        if cashier:
            info_left.append([_p('الكاشير', styles['label']), _p(cashier, styles['value'])])

    info_right = []
    if sale.customer:
        info_right = [
            [_p('العميل', styles['label']), _p(sale.customer.name, styles['value'])],
            [_p('الهاتف', styles['label']), _p(sale.customer.phone or '—', styles['value'])],
        ]
    else:
        info_right = [
            [_p('العميل', styles['label']), _p('زائر / نقدي', styles['value'])],
        ]

    left_tbl = Table(info_left, colWidths=[28 * mm, 48 * mm])
    left_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COLOR_BG_SOFT),
        ('BOX', (0, 0), (-1, -1), 0.6, COLOR_PRIMARY_SOFT),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))

    right_tbl = Table(info_right, colWidths=[22 * mm, 54 * mm])
    right_tbl.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), COLOR_ROW_ALT),
        ('BOX', (0, 0), (-1, -1), 0.6, COLOR_BORDER),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 6),
        ('RIGHTPADDING', (0, 0), (-1, -1), 6),
    ]))

    meta_row = Table([[right_tbl, left_tbl]], colWidths=[82 * mm, 80 * mm])
    meta_row.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    elements.append(meta_row)
    elements.append(Spacer(1, 12))

    # —— جدول المنتجات ——
    elements.append(_p('تفاصيل المنتجات', styles['section']))
    elements.append(Spacer(1, 4))

    header = [
        _p('#', styles['cell_hdr']),
        _p('المنتج', styles['cell_hdr']),
        _p('الكمية', styles['cell_hdr']),
        _p('السعر', styles['cell_hdr']),
        _p('الإجمالي', styles['cell_hdr']),
    ]
    data = [header]
    items = list(sale.items.all())
    for idx, item in enumerate(items, start=1):
        data.append([
            _p(str(idx), styles['cell']),
            _product_label_paragraph(
                item.product_name,
                styles['cell_name'],
                imei=item.imei or '',
                sku=item.sku or '',
            ),
            _p(str(item.quantity), styles['cell']),
            _p(_money(item.unit_price, currency), styles['cell']),
            _p(_money(item.line_total, currency), styles['cell']),
        ])

    items_table = Table(data, colWidths=[10 * mm, 78 * mm, 18 * mm, 28 * mm, 28 * mm])
    style_cmds = [
        ('BACKGROUND', (0, 0), (-1, 0), COLOR_PRIMARY),
        ('TEXTCOLOR', (0, 0), (-1, 0), COLOR_WHITE),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 7),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 7),
        ('LEFTPADDING', (0, 0), (-1, -1), 4),
        ('RIGHTPADDING', (0, 0), (-1, -1), 4),
        ('BOX', (0, 0), (-1, -1), 0.7, COLOR_PRIMARY),
        ('LINEBELOW', (0, 0), (-1, 0), 0, COLOR_PRIMARY),
        ('LINEBELOW', (0, 1), (-1, -1), 0.4, COLOR_BORDER),
    ]
    for i in range(1, len(data)):
        if i % 2 == 0:
            style_cmds.append(('BACKGROUND', (0, i), (-1, i), COLOR_ROW_ALT))
        else:
            style_cmds.append(('BACKGROUND', (0, i), (-1, i), COLOR_WHITE))
    items_table.setStyle(TableStyle(style_cmds))
    elements.append(items_table)
    elements.append(Spacer(1, 10))

    # —— ملخص المبالغ ——
    summary_rows = [
        ('المجموع الفرعي', sale.subtotal, False),
        ('الخصم', sale.discount, False),
        ('الضريبة', sale.tax_amount, False),
    ]
    if sale.total_returned > 0:
        summary_rows.append(('المرتجعات', -sale.total_returned, False))
        summary_rows.append(('الصافي', sale.net_total, True))
    else:
        summary_rows.append(('الإجمالي', sale.total, True))
    summary_rows.append(('المدفوع', sale.amount_paid, False))
    if due > 0:
        summary_rows.append(('المتبقي', due, False))

    tot_data = []
    for label, val, is_grand in summary_rows:
        if is_grand:
            tot_data.append([
                _p(_money(abs(val), currency), styles['grand_val']),
                _p(label, styles['grand_label']),
            ])
        else:
            tot_data.append([
                _p(_money(abs(val), currency), styles['total_val']),
                _p(label, styles['total_label']),
            ])

    tot_table = Table(tot_data, colWidths=[40 * mm, 40 * mm])
    tot_cmds = [
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
        ('BOX', (0, 0), (-1, -1), 0.8, COLOR_PRIMARY_SOFT),
        ('BACKGROUND', (0, 0), (-1, -1), COLOR_BG_SOFT),
        ('LINEBELOW', (0, 0), (-1, -2), 0.3, COLOR_BORDER),
    ]
    for i, (label, _, is_grand) in enumerate(summary_rows):
        if is_grand:
            tot_cmds.append(('BACKGROUND', (0, i), (-1, i), COLOR_PRIMARY))
            tot_cmds.append(('TOPPADDING', (0, i), (-1, i), 8))
            tot_cmds.append(('BOTTOMPADDING', (0, i), (-1, i), 8))
        elif label == 'المتبقي' and due > 0:
            tot_cmds.append(('TEXTCOLOR', (0, i), (0, i), COLOR_DANGER))
        elif label == 'المدفوع':
            tot_cmds.append(('TEXTCOLOR', (0, i), (0, i), COLOR_SUCCESS))
    tot_table.setStyle(TableStyle(tot_cmds))

    totals_wrap = Table([['', tot_table]], colWidths=[82 * mm, 80 * mm])
    totals_wrap.setStyle(TableStyle([
        ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 0),
        ('RIGHTPADDING', (0, 0), (-1, -1), 0),
    ]))
    elements.append(KeepTogether([totals_wrap]))

    # —— تذييل مخصص للمتجر ——
    footer_text = ''
    try:
        if hasattr(store, 'settings') and store.settings and store.settings.invoice_footer:
            footer_text = store.settings.invoice_footer.strip()
    except Exception:
        pass

    elements.append(Spacer(1, 16))
    elements.append(HRFlowable(width='100%', thickness=0.6, color=COLOR_BORDER, spaceBefore=2, spaceAfter=8))
    if footer_text:
        elements.append(_p(footer_text, styles['footer']))
        elements.append(Spacer(1, 4))
    elements.append(_p('شكراً لتعاملكم معنا', styles['footer']))

    def _on_page(canvas, doc_):
        _draw_page_chrome(canvas, doc_, store.name)

    doc.build(elements, onFirstPage=_on_page, onLaterPages=_on_page)
    buffer.seek(0)
    return buffer


_CURRENCY_NAMES = {
    'USD': 'دولار أمريكي',
    'EUR': 'يورو',
    'GBP': 'جنيه إسترليني',
    'TRY': 'ليرة تركية',
    'SYP': 'ليرة سورية',
    'IQD': 'دينار عراقي',
    'LBP': 'ليرة لبنانية',
    'JOD': 'دينار أردني',
    'SAR': 'ريال سعودي',
    'AED': 'درهم إماراتي',
    'EGP': 'جنيه مصري',
    'QAR': 'ريال قطري',
    'KWD': 'دينار كويتي',
}

_CURRENCY_SYMBOLS = {
    'USD': '$',
    'EUR': '€',
    'GBP': '£',
    'TRY': '₺',
    'SYP': 'ل.س',
    'IQD': 'د.ع',
    'LBP': 'ل.ل',
    'JOD': 'د.أ',
    'SAR': 'ر.س',
    'AED': 'د.إ',
    'EGP': 'ج.م',
    'QAR': 'ر.ق',
    'KWD': 'د.ك',
}


def _qty_text(value):
    text = format(value, 'f') if not isinstance(value, str) else value
    try:
        from decimal import Decimal
        text = format(Decimal(str(value)), 'f')
    except Exception:
        text = str(value)
    if '.' in text:
        text = text.rstrip('0').rstrip('.')
    return text or '0'


def _receipt_amount(amount, currency):
    """Currency symbol glued to the number: $120.00"""
    code = (currency or 'USD').upper()
    raw = _money(amount, code)
    number = raw[1:].strip() if raw.startswith('$') else raw.strip()
    symbol = _CURRENCY_SYMBOLS.get(code, code)
    if any('\u0600' <= ch <= '\u06FF' for ch in symbol) or len(symbol) > 1:
        return f'{symbol} {number}'
    return f'{symbol}{number}'


def generate_receipt_pdf(sale):
    """Narrow thermal receipt (80mm) for POS invoice printers. A4 invoice is unchanged."""
    _register_fonts()
    buffer = io.BytesIO()
    store = sale.store
    currency = (sale.currency or store.currency or 'USD').upper()
    page_w = 80 * mm
    margin = 3.2 * mm
    usable = page_w - 2 * margin

    method_labels = {
        'cash': 'نقدي',
        'electronic': 'إلكتروني',
        'partial': 'جزئي / آجل',
        'card': 'بطاقة',
        'bank_transfer': 'تحويل بنكي',
        'e_wallet': 'محفظة إلكترونية',
        'other': 'أخرى',
    }
    method = method_labels.get(sale.payment_method, sale.payment_method)
    due = max(sale.total - sale.total_returned - sale.amount_paid, 0)
    items = list(sale.items.all())
    currency_name = _CURRENCY_NAMES.get(currency, currency)

    center = ParagraphStyle(
        'RcCenter', fontName=_BOLD, fontSize=12, leading=15,
        alignment=TA_CENTER, textColor=COLOR_TEXT,
    )
    center_sm = ParagraphStyle(
        'RcCenterSm', fontName=_FONT, fontSize=8, leading=11,
        alignment=TA_CENTER, textColor=COLOR_TEXT,
    )
    center_muted = ParagraphStyle(
        'RcCenterMuted', fontName=_FONT, fontSize=7.5, leading=10,
        alignment=TA_CENTER, textColor=COLOR_MUTED,
    )
    left = ParagraphStyle(
        'RcLeft', fontName=_BOLD, fontSize=8, leading=11,
        alignment=TA_LEFT, textColor=COLOR_TEXT,
    )
    amount = ParagraphStyle(
        'RcAmount', fontName=_BOLD, fontSize=8.5, leading=11,
        alignment=TA_RIGHT, textColor=COLOR_TEXT,
    )
    amount_b = ParagraphStyle(
        'RcAmountB', fontName=_BOLD, fontSize=9, leading=12,
        alignment=TA_RIGHT, textColor=COLOR_TEXT,
    )
    right_b = ParagraphStyle(
        'RcRightB', fontName=_BOLD, fontSize=9, leading=12,
        alignment=TA_RIGHT, textColor=COLOR_TEXT,
    )
    meta = ParagraphStyle(
        'RcMeta', fontName=_FONT, fontSize=7.5, leading=10,
        alignment=TA_RIGHT, textColor=COLOR_MUTED,
    )
    grand_l = ParagraphStyle(
        'RcGrandL', fontName=_BOLD, fontSize=10, leading=13,
        alignment=TA_RIGHT, textColor=COLOR_WHITE,
    )
    grand_v = ParagraphStyle(
        'RcGrandV', fontName=_BOLD, fontSize=10, leading=13,
        alignment=TA_RIGHT, textColor=COLOR_WHITE,
    )

    def rule(thick=0.4):
        return HRFlowable(width='100%', thickness=thick, color=COLOR_TEXT, spaceBefore=2, spaceAfter=3)

    def kv(label, value, *, bold=False, grand=False):
        label_style = grand_l if grand else (right_b if bold else meta)
        value_style = grand_v if grand else (amount_b if bold else amount)
        table = Table(
            [[_p(value, value_style), _p(label, label_style)]],
            colWidths=[usable * 0.58, usable * 0.42],
        )
        cmds = [
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 1),
            ('RIGHTPADDING', (0, 0), (-1, -1), 1),
            ('TOPPADDING', (0, 0), (-1, -1), 2 if not grand else 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2 if not grand else 5),
            ('ALIGN', (0, 0), (0, 0), 'RIGHT'),
            ('ALIGN', (1, 0), (1, 0), 'RIGHT'),
        ]
        if grand:
            cmds.append(('BACKGROUND', (0, 0), (-1, -1), COLOR_TEXT))
        table.setStyle(TableStyle(cmds))
        return table

    elements = [
        _p(store.name, center),
        _p('فاتورة مبيعات', center_sm),
    ]
    if store.phone:
        elements.append(_p(store.phone, center_muted))
    if store.address:
        elements.append(_p(store.address[:70], center_muted))
    elements.append(Spacer(1, 1))
    elements.append(_p(f'العملة: {currency_name} ({currency})', center))
    elements.append(rule(0.8))

    elements.append(kv('رقم الفاتورة', sale.invoice_number, bold=True))
    elements.append(kv('التاريخ', sale.created_at.strftime('%Y-%m-%d  %H:%M')))
    elements.append(kv('طريقة الدفع', method))
    elements.append(kv('العملة', f'{currency_name} — {currency}', bold=True))
    if sale.customer_id:
        elements.append(kv('العميل', sale.customer.name, bold=True))
        if sale.customer.phone:
            elements.append(kv('هاتف العميل', sale.customer.phone))
    else:
        elements.append(kv('العميل', 'زائر'))
    if sale.created_by_id:
        try:
            user = sale.created_by
            cashier = (user.get_full_name() or user.username) if user else ''
        except Exception:
            cashier = ''
        if cashier:
            elements.append(kv('الكاشير', cashier))

    elements.append(rule(0.6))
    elements.append(_p('الأصناف', right_b))

    for item in items:
        elements.append(_p(item.product_name, right_b))
        if item.imei:
            elements.append(_p(f'IMEI: {item.imei}', meta))
        elif item.sku:
            elements.append(_p(f'SKU: {item.sku}', meta))
        detail = Table(
            [[
                _p(_receipt_amount(item.line_total, currency), amount),
                _p(f'{_qty_text(item.quantity)} × {_receipt_amount(item.unit_price, currency)}', meta),
            ]],
            colWidths=[usable * 0.42, usable * 0.58],
        )
        detail.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (-1, -1), 0),
            ('TOPPADDING', (0, 0), (-1, -1), 0),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 1),
            ('LINEBELOW', (0, 0), (-1, -1), 0.2, COLOR_BORDER),
        ]))
        elements.append(detail)
        elements.append(Spacer(1, 1.5))

    elements.append(rule(0.5))
    elements.append(kv('المجموع', _receipt_amount(sale.subtotal, currency)))
    if sale.discount and sale.discount > 0:
        elements.append(kv('الخصم', _receipt_amount(sale.discount, currency)))
    if sale.tax_amount and sale.tax_amount > 0:
        elements.append(kv('الضريبة', _receipt_amount(sale.tax_amount, currency)))
    if sale.total_returned and sale.total_returned > 0:
        elements.append(kv('المرتجعات', _receipt_amount(sale.total_returned, currency)))
        elements.append(kv('الصافي', _receipt_amount(sale.net_total, currency), grand=True))
    else:
        elements.append(kv('الإجمالي', _receipt_amount(sale.total, currency), grand=True))
    elements.append(kv('المدفوع', _receipt_amount(sale.amount_paid, currency), bold=True))
    if due > 0:
        elements.append(kv('المتبقي', _receipt_amount(due, currency), bold=True))

    payments = list(sale.payments.all()[:6])
    if len(payments) > 1:
        elements.append(Spacer(1, 2))
        elements.append(_p('الدفعات', right_b))
        for pay in payments:
            pay_name = method_labels.get(pay.method, pay.method)
            elements.append(kv(pay_name, _receipt_amount(pay.amount, currency)))

    if sale.notes:
        elements.append(Spacer(1, 2))
        elements.append(_p(sale.notes[:120], center_muted))

    footer_text = ''
    try:
        if hasattr(store, 'settings') and store.settings and store.settings.invoice_footer:
            footer_text = store.settings.invoice_footer.strip()
    except Exception:
        footer_text = ''

    elements.append(Spacer(1, 3))
    elements.append(rule(0.4))
    if footer_text:
        elements.append(_p(footer_text, center_sm))
    elements.append(_p('شكراً لتعاملكم معنا', center_sm))
    elements.append(_p(f'جميع المبالغ بعملة {currency}', center_muted))

    top_margin = 3 * mm
    bottom_margin = 4 * mm
    content_h = 0
    for element in elements:
        _w, height = element.wrap(usable, 10000)
        content_h += height
    page_h = max(70 * mm, content_h + top_margin + bottom_margin + 2 * mm)
    doc = SimpleDocTemplate(
        buffer,
        pagesize=(page_w, page_h),
        rightMargin=margin,
        leftMargin=margin,
        topMargin=top_margin,
        bottomMargin=bottom_margin,
    )
    doc.build(elements)
    buffer.seek(0)
    return buffer


def pdf_http_response(sale, *, paper='a4'):
    if paper == 'receipt':
        buffer = generate_receipt_pdf(sale)
    else:
        buffer = generate_invoice_pdf(sale)
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{sale.invoice_number}.pdf"'
    response['Content-Length'] = len(response.content)
    return response
