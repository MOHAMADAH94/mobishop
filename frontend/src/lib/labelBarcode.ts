/** Helpers for label barcode symbology — mirrors backend detection. */

export function ean13CheckDigit(body12: string): string {
  let total = 0
  for (let i = 0; i < 12; i++) {
    const n = Number(body12[i])
    total += n * (i % 2 === 0 ? 1 : 3)
  }
  return String((10 - (total % 10)) % 10)
}

export function isValidEan13(code: string): boolean {
  if (!/^\d{13}$/.test(code)) return false
  return ean13CheckDigit(code.slice(0, 12)) === code[12]
}

export function isValidUpca(code: string): boolean {
  if (!/^\d{12}$/.test(code)) return false
  return isValidEan13(`0${code}`)
}

export function jsBarcodeFormat(code: string): 'EAN13' | 'UPC' | 'CODE128' {
  if (isValidEan13(code)) return 'EAN13'
  if (isValidUpca(code)) return 'UPC'
  return 'CODE128'
}
