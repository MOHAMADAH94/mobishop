import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'
import { resolveCurrency, DEFAULT_CURRENCY, isZeroDecimalCurrency } from './currencies.ts'

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

const EN = 'en-GB'

export function formatNumber(value: string | number, decimals = 0) {
  const num = typeof value === 'string' ? parseFloat(value) : value
  return new Intl.NumberFormat(EN, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
    numberingSystem: 'latn',
  }).format(num || 0)
}

export function formatMoney(value: string | number, currency = DEFAULT_CURRENCY) {
  const num = typeof value === 'string' ? parseFloat(value) : value
  const code = resolveCurrency(currency)
  const whole = isZeroDecimalCurrency(code)
  // إجماليات/مدفوعات تظهر منزلتين؛ أسعار البيع قد تصل إلى 4 منازل عند الحاجة
  const opts: Intl.NumberFormatOptions = {
    style: 'currency',
    minimumFractionDigits: whole ? 0 : 2,
    maximumFractionDigits: whole ? 0 : 4,
    numberingSystem: 'latn',
  }
  try {
    return new Intl.NumberFormat(EN, { ...opts, currency: code }).format(num || 0)
  } catch {
    return new Intl.NumberFormat(EN, { ...opts, currency: DEFAULT_CURRENCY }).format(num || 0)
  }
}

/** Compact money for thermal labels — avoids "5.0000 USD" clipping to "5.0000 U". */
export function formatLabelMoney(value: string | number, currency = DEFAULT_CURRENCY) {
  const num = typeof value === 'string' ? parseFloat(value) : value
  const code = resolveCurrency(currency || DEFAULT_CURRENCY)
  const amount =
    !Number.isFinite(num) || num === 0
      ? '0'
      : Number.isInteger(num)
        ? String(num)
        : String(Math.round(num * 100) / 100).replace(/\.?0+$/, '')
  const symbols: Record<string, string> = {
    USD: '$',
    EUR: '€',
    GBP: '£',
    IQD: 'د.ع',
    SYP: 'ل.س',
  }
  if (symbols[code]) return `${symbols[code]}${amount}`
  return `${amount} ${code}`
}

export function formatDate(value: string) {
  return new Intl.DateTimeFormat(EN, {
    dateStyle: 'medium',
    timeStyle: 'short',
    calendar: 'gregory',
    numberingSystem: 'latn',
  }).format(new Date(value))
}

export function formatDateShort(value: string) {
  return new Intl.DateTimeFormat(EN, {
    month: 'short',
    day: 'numeric',
    calendar: 'gregory',
    numberingSystem: 'latn',
  }).format(new Date(value))
}
