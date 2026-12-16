import { useEffect, useRef } from 'react'
import JsBarcode from 'jsbarcode'
import { jsBarcodeFormat } from '../../lib/labelBarcode'

/** Vector barcode with quiet zone — avoid CSS stretch/transform on the SVG. */
export function LabelBarcodeSvg({
  value,
  format,
  height = 40,
  moduleWidth = 1.5,
  className,
}: {
  value: string
  format?: string
  height?: number
  moduleWidth?: number
  className?: string
}) {
  const ref = useRef<SVGSVGElement>(null)

  useEffect(() => {
    if (!ref.current || !value) return
    const fmt = format || jsBarcodeFormat(value)
    try {
      JsBarcode(ref.current, value, {
        format: fmt,
        displayValue: false,
        margin: 1,
        width: moduleWidth,
        height,
        background: '#ffffff',
        lineColor: '#000000',
      })
    } catch {
      try {
        JsBarcode(ref.current, value, {
          format: 'CODE128',
          displayValue: false,
          margin: 1,
          width: moduleWidth,
          height,
          background: '#ffffff',
          lineColor: '#000000',
        })
      } catch {
        /* invalid */
      }
    }
  }, [value, format, height, moduleWidth])

  if (!value) {
    return <span className="text-[10px] text-red-600">لا يوجد باركود</span>
  }

  return (
    <svg
      ref={ref}
      className={className}
      style={{ maxWidth: '100%', width: 'auto', height: 'auto', display: 'block' }}
    />
  )
}
