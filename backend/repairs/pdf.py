import io
import os

from django.http import HttpResponse
from django.utils import timezone
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from repairs.services import repair_outstanding
from sales import pdf as sales_pdf


def _text(value):
    return '' if value is None else str(value).strip()


def _lines(text, style):
    raw = _text(text)
    if not raw:
        return [sales_pdf._p('—', style)]
    parts = []
    for line in raw.splitlines() or [raw]:
        line = line.strip()
        if line:
            parts.append(sales_pdf._markup_text(sales_pdf._reshape(line), style))
    if not parts:
        return [sales_pdf._p('—', style)]
    return [Paragraph('<br/>'.join(parts), style)]


def _when(value):
    if not value:
        return '—'
    if timezone.is_aware(value):
        value = timezone.localtime(value)
    return value.strftime('%Y-%m-%d  %H:%M')


def _customer_name(order):
    if order.customer_id and order.customer:
        return order.customer.name or order.customer_name or '—'
    return order.customer_name or '—'


def _customer_phone(order):
    if order.customer_phone:
        return order.customer_phone
    if order.customer_id and order.customer:
        return order.customer.phone or ''
    return ''


def _device(order):
    device = ' '.join(part for part in (_text(order.device_brand), _text(order.device_model)) if part)
    return device or '—'


def _barcode(code, max_width):
    code = _text(code)
    if not code:
        return None
    try:
        from reportlab.graphics.barcode import createBarcodeDrawing
        drawing = createBarcodeDrawing('Code128', value=code, barWidth=0.9, barHeight=11 * mm, humanReadable=False, quiet=True)
        width = float(drawing.width) or 1
        if width > max_width:
            scale = max_width / width
            drawing.scale(scale, 1)
            drawing.width = width * scale
        drawing.hAlign = 'CENTER'
        return drawing
    except Exception:
        return None


def generate_repair_receipt_pdf(order):
    """إيصال استلام صيانة حراري 80mm. لا يغيّر فواتير المبيعات."""
    sales_pdf._register_fonts()
    buffer = io.BytesIO()
    store = order.store
    currency = (order.currency or store.currency or 'USD').upper()
    page_w = 80 * mm
    margin = 3.2 * mm
    usable = page_w - 2 * margin
    money = lambda amount: sales_pdf._receipt_amount(amount, currency)
    p = sales_pdf._p

    center = ParagraphStyle('RpCenter', fontName=sales_pdf._BOLD, fontSize=12, leading=15, alignment=TA_CENTER, textColor=sales_pdf.COLOR_TEXT)
    center_sm = ParagraphStyle('RpCenterSm', fontName=sales_pdf._FONT, fontSize=8, leading=11, alignment=TA_CENTER, textColor=sales_pdf.COLOR_TEXT)
    center_muted = ParagraphStyle('RpCenterMuted', fontName=sales_pdf._FONT, fontSize=7.5, leading=10, alignment=TA_CENTER, textColor=sales_pdf.COLOR_MUTED)
    ticket = ParagraphStyle('RpTicket', fontName=sales_pdf._BOLD, fontSize=13, leading=16, alignment=TA_CENTER, textColor=sales_pdf.COLOR_PRIMARY_DARK)
    meta = ParagraphStyle('RpMeta', fontName=sales_pdf._FONT, fontSize=7.5, leading=10, alignment=TA_RIGHT, textColor=sales_pdf.COLOR_MUTED)
    amount = ParagraphStyle('RpAmount', fontName=sales_pdf._BOLD, fontSize=8.5, leading=11, alignment=TA_RIGHT, textColor=sales_pdf.COLOR_TEXT)
    amount_b = ParagraphStyle('RpAmountB', fontName=sales_pdf._BOLD, fontSize=9, leading=12, alignment=TA_RIGHT, textColor=sales_pdf.COLOR_TEXT)
    right_b = ParagraphStyle('RpRightB', fontName=sales_pdf._BOLD, fontSize=9, leading=12, alignment=TA_RIGHT, textColor=sales_pdf.COLOR_TEXT)
    body = ParagraphStyle('RpBody', fontName=sales_pdf._FONT, fontSize=8.5, leading=12, alignment=TA_RIGHT, textColor=sales_pdf.COLOR_TEXT)
    grand_l = ParagraphStyle('RpGrandL', fontName=sales_pdf._BOLD, fontSize=10, leading=13, alignment=TA_RIGHT, textColor=sales_pdf.COLOR_WHITE)
    grand_v = ParagraphStyle('RpGrandV', fontName=sales_pdf._BOLD, fontSize=10, leading=13, alignment=TA_RIGHT, textColor=sales_pdf.COLOR_WHITE)

    def rule(thick=0.4):
        return HRFlowable(width='100%', thickness=thick, color=sales_pdf.COLOR_TEXT, spaceBefore=2, spaceAfter=3)

    def kv(label, value, *, bold=False, grand=False):
        label_style = grand_l if grand else (right_b if bold else meta)
        value_style = grand_v if grand else (amount_b if bold else amount)
        table = Table(
            [[p(value, value_style), p(label, label_style)]],
            colWidths=[usable * 0.58, usable * 0.42],
        )
        cmds = [
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LEFTPADDING', (0, 0), (-1, -1), 1),
            ('RIGHTPADDING', (0, 0), (-1, -1), 1),
            ('TOPPADDING', (0, 0), (-1, -1), 2 if not grand else 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 2 if not grand else 5),
        ]
        if grand:
            cmds.append(('BACKGROUND', (0, 0), (-1, -1), sales_pdf.COLOR_TEXT))
        table.setStyle(TableStyle(cmds))
        return table

    elements = [
        p(store.name, center),
        p('إيصال استلام صيانة', center_sm),
    ]
    if store.phone:
        elements.append(p(store.phone, center_muted))
    if store.address:
        elements.append(p(store.address[:70], center_muted))
    elements.append(Spacer(1, 2))
    elements.append(p('رقم الإيصال', center_muted))
    elements.append(p(order.ticket_number, ticket))
    code = _barcode(order.ticket_number, usable)
    if code is not None:
        elements.append(Spacer(1, 1))
        elements.append(code)
    elements.append(rule(0.8))

    elements.append(kv('الحالة', order.get_status_display(), bold=True))
    elements.append(kv('تاريخ الاستلام', _when(order.received_at)))
    if order.estimated_delivery:
        elements.append(kv('التسليم المتوقع', order.estimated_delivery.strftime('%Y-%m-%d')))
    elements.append(kv('العميل', _customer_name(order), bold=True))
    phone = _customer_phone(order)
    if phone:
        elements.append(kv('هاتف العميل', phone))

    elements.append(rule(0.6))
    elements.append(p('بيانات الجهاز', right_b))
    elements.append(kv('الجهاز', _device(order), bold=True))
    if order.imei:
        elements.append(kv('IMEI', order.imei, bold=True))
    elements.append(Spacer(1, 2))
    elements.append(p('وصف العطل', meta))
    elements.extend(_lines(order.issue_description, body))
    if _text(order.diagnosis):
        elements.append(Spacer(1, 2))
        elements.append(p('التشخيص', meta))
        elements.extend(_lines(order.diagnosis, body))
    if _text(order.notes):
        elements.append(Spacer(1, 2))
        elements.append(p('ملاحظات', meta))
        elements.extend(_lines(order.notes, body))

    elements.append(rule(0.5))
    elements.append(kv('أجرة اليد', money(order.labor_cost)))
    elements.append(kv('تكلفة القطع', money(order.parts_cost)))
    elements.append(kv('الإجمالي', money(order.total_cost), grand=True))
    elements.append(kv('العربون / المدفوع', money(order.deposit_paid), bold=True))
    due = repair_outstanding(order)
    elements.append(kv('المتبقي', money(due), bold=True))

    elements.append(Spacer(1, 3))
    elements.append(rule(0.4))
    elements.append(p('احتفظ بهذا الإيصال لاستلام الجهاز', center_sm))
    elements.append(p('رقم الإيصال يكفي لمعرفة حالة الجهاز', center_muted))
    elements.append(p(f'جميع المبالغ بعملة {currency}', center_muted))

    top_margin = 3 * mm
    bottom_margin = 4 * mm
    content_h = 0
    for element in elements:
        _w, height = element.wrap(usable, 10000)
        content_h += height
    page_h = max(70 * mm, content_h + top_margin + bottom_margin + 16 * mm)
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


def generate_repair_a4_pdf(order):
    sales_pdf._register_fonts()
    buffer = io.BytesIO()
    store = order.store
    currency = (order.currency or store.currency or 'USD').upper()
    styles = sales_pdf._styles()
    p = sales_pdf._p
    money = lambda amount: sales_pdf._money(amount, currency)

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=14 * mm,
        leftMargin=14 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )

    logo_path = sales_pdf._resolve_logo_path(store)
    logo_cell = ''
    if logo_path and os.path.exists(logo_path):
        try:
            from reportlab.platypus import Image as RLImage
            logo_cell = RLImage(logo_path, width=16 * mm, height=16 * mm, kind='proportional')
        except Exception:
            logo_cell = ''

    title_block = [p(store.name, styles['store']), Spacer(1, 2), p('إيصال استلام صيانة', styles['section'])]
    if store.phone:
        title_block.append(p(store.phone, styles['label']))
    if store.address:
        title_block.append(p(store.address[:80], styles['label']))

    badge = Table([[p('صيانة', styles['badge'])]], colWidths=[28 * mm])
    badge.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), sales_pdf.COLOR_PRIMARY),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    header = Table([[logo_cell, title_block, badge]], colWidths=[20 * mm, 110 * mm, 32 * mm])
    header.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('LEFTPADDING', (0, 0), (-1, -1), 2),
        ('RIGHTPADDING', (0, 0), (-1, -1), 2),
    ]))

    def box(rows):
        table = Table(rows, colWidths=[40 * mm, 122 * mm])
        table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), sales_pdf.COLOR_BG_SOFT),
            ('BOX', (0, 0), (-1, -1), 0.6, sales_pdf.COLOR_PRIMARY_SOFT),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('LEFTPADDING', (0, 0), (-1, -1), 6),
            ('RIGHTPADDING', (0, 0), (-1, -1), 6),
            ('LINEBELOW', (0, 0), (-1, -2), 0.3, sales_pdf.COLOR_BORDER),
        ]))
        return table

    def row(label, value):
        return [p(label, styles['label']), p(value, styles['value'])]

    info = [
        row('رقم الإيصال', order.ticket_number),
        row('حالة الجهاز', order.get_status_display()),
        row('تاريخ الاستلام', _when(order.received_at)),
        row('العميل', _customer_name(order)),
        row('هاتف العميل', _customer_phone(order) or '—'),
        row('الجهاز', _device(order)),
        row('IMEI', order.imei or '—'),
    ]
    if order.estimated_delivery:
        info.append(row('التسليم المتوقع', order.estimated_delivery.strftime('%Y-%m-%d')))

    elements = [
        header,
        Spacer(1, 4),
        HRFlowable(width='100%', thickness=2, color=sales_pdf.COLOR_PRIMARY, spaceBefore=2, spaceAfter=8),
        box(info),
        Spacer(1, 10),
        p('وصف العطل', styles['section']),
        Spacer(1, 3),
        *_lines(order.issue_description, styles['meta']),
    ]
    if _text(order.diagnosis):
        elements.extend([Spacer(1, 8), p('التشخيص', styles['section']), Spacer(1, 3), *_lines(order.diagnosis, styles['meta'])])
    if _text(order.notes):
        elements.extend([Spacer(1, 8), p('ملاحظات', styles['section']), Spacer(1, 3), *_lines(order.notes, styles['meta'])])

    costs = [
        row('أجرة اليد', money(order.labor_cost)),
        row('تكلفة القطع', money(order.parts_cost)),
        row('الإجمالي', money(order.total_cost)),
        row('العربون / المدفوع', money(order.deposit_paid)),
        row('المتبقي', money(repair_outstanding(order))),
    ]
    elements.extend([
        Spacer(1, 10),
        box(costs),
        Spacer(1, 12),
    ])
    code = _barcode(order.ticket_number, 70 * mm)
    if code is not None:
        elements.append(code)
        elements.append(Spacer(1, 4))
    elements.append(p('احتفظ برقم الإيصال لاستلام الجهاز ومعرفة حالته.', styles['footer']))

    def chrome(canvas, doc_):
        sales_pdf._draw_page_chrome(canvas, doc_, store.name)

    doc.build(elements, onFirstPage=chrome, onLaterPages=chrome)
    buffer.seek(0)
    return buffer


def repair_pdf_response(order, *, paper='receipt'):
    buffer = generate_repair_a4_pdf(order) if paper == 'a4' else generate_repair_receipt_pdf(order)
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'inline; filename="{order.ticket_number}.pdf"'
    response['Content-Length'] = len(response.content)
    return response
