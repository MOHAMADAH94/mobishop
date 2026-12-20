const ARABIC_INDIC = '٠١٢٣٤٥٦٧٨٩'
const EASTERN_ARABIC = '۰۱۲۳۴۵۶۷۸۹'

/** Convert Arabic/Persian digits and separators to Latin so parseFloat can read them. */
export function normalizeDigits(value: string): string {
  let out = ''
  for (const ch of String(value ?? '')) {
    const arabic = ARABIC_INDIC.indexOf(ch)
    if (arabic >= 0) {
      out += String(arabic)
      continue
    }
    const eastern = EASTERN_ARABIC.indexOf(ch)
    if (eastern >= 0) {
      out += String(eastern)
      continue
    }
    if (ch === '٫' || ch === ',') out += '.'
    else if (ch === '٬') continue
    else out += ch
  }
  return out
}

export function parseLooseNumber(value: string | number | null | undefined): number {
  if (typeof value === 'number') return value
  if (value == null) return NaN
  const text = normalizeDigits(String(value)).trim()
  if (!text) return NaN
  return parseFloat(text)
}

export function parseLooseInt(value: string | number | null | undefined): number {
  if (typeof value === 'number') return Math.trunc(value)
  if (value == null) return NaN
  const text = normalizeDigits(String(value)).trim()
  if (!text) return NaN
  return parseInt(text, 10)
}
