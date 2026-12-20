export interface LocalReceiptLine {
  name: string
  quantity: string
  unitPrice: string
  lineTotal: string
}

export interface LocalReceipt {
  storeName: string
  invoice: string
  currency: string
  createdAt: string
  lines: LocalReceiptLine[]
  subtotal: string
  discount: string
  tax: string
  total: string
  paid: string
  footer?: string
}

function escapeHtml(value: string) {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
}

/** Print a local receipt snapshot. Does not create or change a sale. */
export function printLocalReceipt(receipt: LocalReceipt) {
  const rows = receipt.lines
    .map(
      (line) => `
        <div class="item">
          <div class="name">${escapeHtml(line.name)}</div>
          <div class="row"><span>${escapeHtml(line.lineTotal)}</span><span>${escapeHtml(line.quantity)} × ${escapeHtml(line.unitPrice)}</span></div>
        </div>`,
    )
    .join('')
  const html = `<!doctype html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="utf-8" />
  <title>${escapeHtml(receipt.invoice)}</title>
  <style>
    @page { size: 80mm auto; margin: 4mm; }
    body { font-family: Tahoma, Arial, sans-serif; width: 72mm; margin: 0 auto; color: #0f172a; }
    h1 { font-size: 16px; text-align: center; margin: 0 0 4px; }
    p { margin: 2px 0; text-align: center; font-size: 12px; }
    .item { border-bottom: 1px solid #e2e8f0; padding: 4px 0; }
    .name { font-weight: 700; font-size: 13px; }
    .row, .sum { display: flex; justify-content: space-between; font-size: 12px; }
    .sum { margin-top: 4px; }
    .total { font-weight: 700; font-size: 14px; margin-top: 6px; }
  </style>
</head>
<body>
  <h1>${escapeHtml(receipt.storeName)}</h1>
  <p>فاتورة مبيعات</p>
  <p>${escapeHtml(receipt.invoice)}</p>
  <p>${escapeHtml(receipt.createdAt)}</p>
  <p>العملة: ${escapeHtml(receipt.currency)}</p>
  ${rows}
  <div class="sum"><span>المجموع</span><span>${escapeHtml(receipt.subtotal)}</span></div>
  <div class="sum"><span>الخصم</span><span>${escapeHtml(receipt.discount)}</span></div>
  <div class="sum"><span>الضريبة</span><span>${escapeHtml(receipt.tax)}</span></div>
  <div class="sum total"><span>الإجمالي</span><span>${escapeHtml(receipt.total)}</span></div>
  <div class="sum"><span>المدفوع</span><span>${escapeHtml(receipt.paid)}</span></div>
  ${receipt.footer ? `<p>${escapeHtml(receipt.footer)}</p>` : ''}
  <p>شكراً لتعاملكم معنا</p>
  <script>window.onload = () => { window.print(); }</script>
</body>
</html>`
  const popup = window.open('', '_blank', 'width=360,height=640')
  if (!popup) return false
  popup.document.open()
  popup.document.write(html)
  popup.document.close()
  return true
}
