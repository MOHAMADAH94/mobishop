import { downloadPdfSafe } from './downloadPdf'
import { formatDate, formatMoney } from './utils'
import type { RepairOrder, Store } from '../types'

function escapeHtml(value: string) {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function printLocalReceipt(order: RepairOrder, store: Store | null | undefined) {
  const currency = order.currency || store?.currency || 'USD'
  const due = order.amount_due || String(Math.max(0, (parseFloat(order.total_cost) || 0) - (parseFloat(order.deposit_paid) || 0)))
  const device = [order.device_brand, order.device_model].filter(Boolean).join(' ') || '—'
  const row = (label: string, value: string) =>
    `<div class="row"><span>${escapeHtml(label)}</span><strong>${escapeHtml(value || '—')}</strong></div>`
  const html = `<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><title>${escapeHtml(order.ticket_number)}</title>
<style>
  @page { size: 80mm auto; margin: 4mm; }
  body { font-family: Tahoma, Arial, sans-serif; width: 72mm; margin: 0 auto; color: #0f172a; font-size: 12px; }
  h1 { font-size: 16px; text-align: center; margin: 0 0 4px; }
  .sub { text-align: center; margin: 0 0 8px; }
  .ticket { text-align: center; font-size: 18px; font-weight: 700; margin: 6px 0; }
  .row { display: flex; justify-content: space-between; gap: 8px; margin: 4px 0; }
  hr { border: 0; border-top: 1px solid #0f172a; margin: 8px 0; }
  .block { white-space: pre-wrap; margin: 4px 0 8px; }
  .muted { color: #64748b; text-align: center; font-size: 11px; }
</style></head><body>
  <h1>${escapeHtml(store?.name || 'موبي شوب')}</h1>
  <p class="sub">إيصال استلام صيانة</p>
  <div class="muted">رقم الإيصال</div>
  <div class="ticket">${escapeHtml(order.ticket_number)}</div>
  <hr>
  ${row('الحالة', order.status_display || order.status)}
  ${row('تاريخ الاستلام', order.received_at ? formatDate(order.received_at) : '—')}
  ${order.estimated_delivery ? row('التسليم المتوقع', order.estimated_delivery) : ''}
  ${row('العميل', order.customer_display || order.customer_name || '—')}
  ${order.customer_phone ? row('هاتف العميل', order.customer_phone) : ''}
  <hr>
  ${row('الجهاز', device)}
  ${order.imei ? row('IMEI', order.imei) : ''}
  <div class="muted" style="text-align:right">وصف العطل</div>
  <div class="block">${escapeHtml(order.issue_description || '—')}</div>
  ${order.diagnosis ? `<div class="muted" style="text-align:right">التشخيص</div><div class="block">${escapeHtml(order.diagnosis)}</div>` : ''}
  ${order.notes ? `<div class="muted" style="text-align:right">ملاحظات</div><div class="block">${escapeHtml(order.notes)}</div>` : ''}
  <hr>
  ${row('أجرة اليد', formatMoney(order.labor_cost, currency))}
  ${row('تكلفة القطع', formatMoney(order.parts_cost, currency))}
  ${row('الإجمالي', formatMoney(order.total_cost, currency))}
  ${row('العربون / المدفوع', formatMoney(order.deposit_paid, currency))}
  ${row('المتبقي', formatMoney(due, currency))}
  <hr>
  <p class="sub">احتفظ بهذا الإيصال لاستلام الجهاز</p>
  <p class="muted">رقم الإيصال يكفي لمعرفة حالة الجهاز</p>
</body></html>`
  const win = window.open('', '_blank')
  if (!win) return
  win.document.open()
  win.document.write(html)
  win.document.close()
  win.focus()
  setTimeout(() => {
    try { win.print() } catch { /* ignore */ }
  }, 300)
}

export function printRepairReceipt(
  order: RepairOrder,
  store: Store | null | undefined,
  onError: (msg: string) => void,
  paper: 'receipt' | 'a4' = 'receipt',
) {
  if (order.id < 0 || !navigator.onLine) {
    printLocalReceipt(order, store)
    return
  }
  const suffix = paper === 'a4' ? 'a4' : 'receipt'
  void downloadPdfSafe(`/repairs/${order.id}/pdf/?paper=${paper}`, `${order.ticket_number}-${suffix}.pdf`, onError)
}
