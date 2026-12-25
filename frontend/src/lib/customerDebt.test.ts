import assert from 'node:assert/strict'
import { test } from 'node:test'
import { customerDebtLines, debtReferenceAmount, formatCustomerDebt } from './customerDebt.ts'
import type { CustomerDebtReference } from '../types'

const sypRef: CustomerDebtReference = {
  type: 'sale',
  reference: 'INV-1',
  amount_due: '10',
  amount_due_original: '150000',
  currency: 'SYP',
  id: 1,
  date: '2026-12-24',
}

test('credit invoice keeps the original currency amount', () => {
  assert.deepEqual(debtReferenceAmount(sypRef, 'USD'), {
    amount: '150000',
    currency: 'SYP',
  })
})

test('customer total uses invoice currency instead of base debt', () => {
  const lines = customerDebtLines(
    { debt: '10', debt_references: [sypRef] },
    'USD',
  )
  assert.deepEqual(lines, [{ amount: '150000', currency: 'SYP' }])
  assert.match(formatCustomerDebt({ debt: '10', debt_references: [sypRef] }, 'USD'), /SYP/)
})

test('mixed invoice currencies stay separate', () => {
  const lines = customerDebtLines(
    {
      debt: '20',
      debt_references: [
        sypRef,
        {
          type: 'sale',
          reference: 'INV-2',
          amount_due: '10',
          amount_due_original: '10',
          currency: 'USD',
          id: 2,
          date: '2026-12-24',
        },
      ],
    },
    'USD',
  )
  assert.equal(lines.length, 2)
  assert.equal(lines.find((line) => line.currency === 'SYP')?.amount, '150000')
  assert.equal(lines.find((line) => line.currency === 'USD')?.amount, '10')
})

test('debt without references stays in the base currency', () => {
  assert.deepEqual(customerDebtLines({ debt: '10' }, 'USD'), [
    { amount: '10', currency: 'USD' },
  ])
})
