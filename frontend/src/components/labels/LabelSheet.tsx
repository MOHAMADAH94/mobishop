import type { LabelFieldKey, LabelJob } from '../../types'
import { LabelBarcodeSvg } from './LabelBarcodeSvg'
import { formatLabelMoney } from '../../lib/utils'

const LABEL_FONT =
  'Tahoma, "Segoe UI", "Noto Naskh Arabic", "Noto Sans Arabic", Arial, sans-serif'

function typeScale(heightMm: number) {
  // Arabic needs optically larger type on thermal stock
  if (heightMm <= 28) {
    return { name: 9, meta: 7, price: 11, code: 6.5, gap: 1, clamp: 2 }
  }
  if (heightMm <= 40) {
    return { name: 10.5, meta: 7.5, price: 12.5, code: 7, gap: 1.5, clamp: 2 }
  }
  if (heightMm <= 55) {
    return { name: 12, meta: 8, price: 14, code: 7.5, gap: 2, clamp: 2 }
  }
  return { name: 13, meta: 8.5, price: 16, code: 8, gap: 2, clamp: 3 }
}

export function LabelSheet({
  labels,
  widthMm,
  heightMm,
  fields,
  marginMm = 1,
  offsetXMm = 0,
  offsetYMm = 0,
  rotateDeg = 0,
  mode = 'preview',
  compact = false,
}: {
  labels: LabelJob[]
  widthMm: number
  heightMm: number
  fields: LabelFieldKey[]
  marginMm?: number
  offsetXMm?: number
  offsetYMm?: number
  rotateDeg?: 0 | 90 | 270 | number
  mode?: 'preview' | 'print'
  compact?: boolean
}) {
  const rotated = rotateDeg === 90 || rotateDeg === 270
  const contentW = rotated ? heightMm : widthMm
  const contentH = rotated ? widthMm : heightMm
  const scale = typeScale(contentH)
  const pad = Math.max(0.6, Math.min(marginMm || 0.8, 1))
  // Reserve name + price + human-readable code, give the rest to the bars (in mm, not loose px)
  const reservedMm = 11 + (fields.includes('barcode_text') ? 3.2 : 0) + pad * 2
  const barcodeMm = Math.max(8, Math.min(14, contentH - reservedMm))
  const barcodeHeight = Math.round(barcodeMm * 3.78)
  const showBarcode = fields.includes('barcode') || fields.includes('barcode_text')
  const activeFields = compact
    ? fields.filter((f) => f === 'name' || f === 'price' || f === 'barcode' || f === 'barcode_text')
    : fields

  const priceText = (job: LabelJob) =>
    job.price_label || formatLabelMoney(job.price, job.currency)

  const moduleFor = (value: string) => {
    const targetPx = Math.max(70, (contentW - pad * 2) * 3.78 * 0.94)
    const modules = Math.max(36, value.length * 11 + 35)
    return Math.max(0.9, Math.min(1.7, targetPx / modules))
  }

  const inner = (job: LabelJob) => (
    <div
      style={{
        width: '100%',
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'flex-start',
        gap: 1,
        minHeight: 0,
        overflow: 'hidden',
        boxSizing: 'border-box',
        padding: `${pad}mm`,
        fontFamily: LABEL_FONT,
      }}
    >
      <div
        dir="rtl"
        style={{
          flex: '0 0 auto',
          minHeight: 0,
          lineHeight: 1.25,
          textAlign: 'right',
          fontFamily: LABEL_FONT,
        }}
      >
        {activeFields.includes('name') && (
          <p
            style={{
              fontWeight: 700,
              fontSize: `${scale.name}pt`,
              lineHeight: 1.25,
              margin: 0,
              overflow: 'hidden',
              display: '-webkit-box',
              WebkitLineClamp: scale.clamp,
              WebkitBoxOrient: 'vertical',
              wordBreak: 'break-word',
            }}
          >
            {job.name}
          </p>
        )}
        {!compact && activeFields.includes('model') && job.model ? (
          <p style={{ fontSize: `${scale.meta}pt`, margin: '2px 0 0', opacity: 0.9 }}>
            {job.model}
          </p>
        ) : null}
        {!compact && activeFields.includes('sku') && job.sku && !activeFields.includes('model') ? (
          <p style={{ fontSize: `${scale.meta}pt`, margin: '2px 0 0' }} dir="ltr">
            SKU: {job.sku}
          </p>
        ) : null}
        {!compact && activeFields.includes('imei') && job.imei ? (
          <p
            style={{ fontSize: `${scale.meta}pt`, margin: '2px 0 0', fontFamily: 'monospace' }}
            dir="ltr"
          >
            IMEI: {job.imei}
          </p>
        ) : null}
        {activeFields.includes('price') ? (
          <p
            dir="ltr"
            style={{
              fontWeight: 800,
              fontSize: contentW <= 32 ? '10pt' : `${Math.min(scale.price, 12)}pt`,
              margin: '1px 0 0',
              lineHeight: 1.05,
              whiteSpace: 'nowrap',
              textAlign: 'center',
              letterSpacing: '0.01em',
            }}
          >
            {priceText(job)}
          </p>
        ) : null}
      </div>

      {showBarcode ? (
        <div
          style={{
            flex: '1 1 auto',
            minHeight: 0,
            maxHeight: `${barcodeMm + (activeFields.includes('barcode_text') ? 3.2 : 0)}mm`,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            justifyContent: 'flex-end',
            textAlign: 'center',
            overflow: 'hidden',
          }}
        >
          {activeFields.includes('barcode') && job.has_barcode ? (
            <LabelBarcodeSvg
              value={job.barcode}
              format={job.jsbarcode_format}
              height={barcodeHeight}
              moduleWidth={moduleFor(job.barcode)}
            />
          ) : null}
          {activeFields.includes('barcode_text') && job.barcode_text ? (
            <p
              style={{
                fontSize: `${scale.code}pt`,
                margin: '2px 0 0',
                fontFamily: 'monospace',
                letterSpacing: '0.03em',
                lineHeight: 1,
              }}
              dir="ltr"
            >
              {job.barcode_text}
            </p>
          ) : null}
          {!job.has_barcode ? (
            <p style={{ fontSize: `${scale.meta}pt`, color: '#b91c1c', margin: 0 }}>بدون باركود</p>
          ) : null}
        </div>
      ) : null}
    </div>
  )

  return (
    <div className={mode === 'print' ? 'label-print-root' : 'space-y-3'}>
      {labels.map((job, idx) => (
        <article
          key={`${job.product_id}-${idx}`}
          className={mode === 'print' ? 'label-print-page' : 'label-preview-card'}
          style={
            mode === 'print'
              ? {
                  width: `${widthMm}mm`,
                  height: `${heightMm}mm`,
                  maxHeight: `${heightMm}mm`,
                  padding: 0,
                  margin: 0,
                  boxSizing: 'border-box',
                  position: 'relative',
                  overflow: 'hidden',
                  background: '#fff',
                  color: '#000',
                  pageBreakAfter: 'always',
                  breakAfter: 'page',
                  breakInside: 'avoid',
                  fontFamily: LABEL_FONT,
                }
              : {
                  width: `min(100%, ${Math.max(widthMm * 3.4, 120)}px)`,
                  aspectRatio: `${widthMm} / ${heightMm}`,
                  padding: rotated ? 0 : `${Math.max(pad, 0.6) * 2.2}px`,
                  background: '#fff',
                  color: '#000',
                  border: '1px solid var(--border)',
                  borderRadius: 8,
                  overflow: 'hidden',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontFamily: LABEL_FONT,
                }
          }
        >
          {rotated ? (
            <div
              style={{
                position: mode === 'print' ? 'absolute' : 'relative',
                left: mode === 'print' ? '50%' : undefined,
                top: mode === 'print' ? '50%' : undefined,
                width: mode === 'print' ? `${contentW}mm` : '72%',
                height: mode === 'print' ? `${contentH}mm` : '92%',
                transform:
                  mode === 'print'
                    ? `translate(-50%, -50%) rotate(${rotateDeg === 270 ? -90 : 90}deg) translate(${offsetXMm}mm, ${offsetYMm}mm)`
                    : `rotate(${rotateDeg === 270 ? -90 : 90}deg)`,
                transformOrigin: 'center center',
                overflow: 'hidden',
              }}
            >
              {inner(job)}
            </div>
          ) : (
            <div
              style={{
                width: '100%',
                height: '100%',
                transform: mode === 'print' ? `translate(${offsetXMm}mm, ${offsetYMm}mm)` : undefined,
              }}
            >
              {inner(job)}
            </div>
          )}
        </article>
      ))}
    </div>
  )
}
