import { resolveCurrency } from './currencies.ts'
import { formatMoney } from './utils.ts'
import type { Customer, CustomerDebtReference } from '../types/index.ts'

export function debtReferenceAmount(
  ref: CustomerDebtReference,
  fallbackCurrency: string,
): { amount: string; currency: string } {
  const currency = resolveCurrency(ref.currency || fallbackCurrency)
  return {
    amount: ref.amount_due_original || ref.amount_due || '0',
    currency,
  }
}

/** إجمالي الدين للعرض بعملة كل فاتورة. المخزّن يبقى بالعملة الأساسية. */
export function customerDebtLines(
  customer: Pick<Customer, 'debt' | 'debt_references'>,
  fallbackCurrency: string,
): { amount: string; currency: string }[] {
  const refs = customer.debt_references || []
  if (!refs.length) {
    return [{ amount: customer.debt || '0', currency: resolveCurrency(fallbackCurrency) }]
  }

  const totals = new Map<string, number>()
  for (const ref of refs) {
    const { amount, currency } = debtReferenceAmount(ref, fallbackCurrency)
    totals.set(currency, (totals.get(currency) || 0) + (parseFloat(amount) || 0))
  }
  return [...totals.entries()].map(([currency, amount]) => ({
    amount: String(amount),
    currency,
  }))
}

export function formatCustomerDebt(
  customer: Pick<Customer, 'debt' | 'debt_references'>,
  fallbackCurrency: string,
) {
  return customerDebtLines(customer, fallbackCurrency)
    .map((line) => formatMoney(line.amount, line.currency))
    .join(' + ')
}
