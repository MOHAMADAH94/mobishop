import { useEffect, useState } from 'react'
import { Banknote, RefreshCw } from 'lucide-react'
import { api, getErrorMessage } from '../../api/client'
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Input'
import { Card, CardHeader, CardTitle } from '../../components/ui/Card'
import { Modal } from '../../components/ui/Modal'
import { EmptyState } from '../../components/ui/EmptyState'
import { useToastStore } from '../../stores/toastStore'
import { useCurrentStore } from '../../hooks/useCurrentStore'
import { formatMoney } from '../../lib/utils'
import type { CashboxPaymentMethodRow } from '../../types'

interface CashboxCurrency {
  code: string
  is_base: boolean
  opening: string
  cash_in: string
  cash_out: string
  balance: string
  breakdown: {
    cash_sales: string
    cash_sale_payments: string
    repair_cash: string
    expenses: string
    purchases: string
    refunds?: string
  }
  payment_methods?: CashboxPaymentMethodRow[]
}

interface CashboxResponse {
  base_currency: string
  currencies: CashboxCurrency[]
  payment_methods?: CashboxPaymentMethodRow[]
  date_from?: string | null
  date_to?: string | null
  ranged?: boolean
}

function todayIso() {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

function weekStartIso() {
  const now = new Date()
  const day = now.getDay()
  const diff = day === 0 ? 6 : day - 1
  now.setDate(now.getDate() - diff)
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const date = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${date}`
}

export function CashboxPage() {
  const store = useCurrentStore()
  const toast = useToastStore((s) => s.add)
  const [data, setData] = useState<CashboxResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [editing, setEditing] = useState<CashboxCurrency | null>(null)
  const [opening, setOpening] = useState('')
  const [saving, setSaving] = useState(false)
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const ranged = Boolean(dateFrom || dateTo)

  const load = async (from = dateFrom, to = dateTo) => {
    if (from && to && from > to) {
      toast('تاريخ البداية يجب أن يكون قبل تاريخ النهاية أو مساوياً له', 'error')
      return
    }
    setLoading(true)
    try {
      const params: Record<string, string> = {}
      if (from) params.date_from = from
      if (to) params.date_to = to
      const { data: res } = await api.get<CashboxResponse>('/stores/cashbox/', { params })
      setData(res)
    } catch (e) {
      toast(getErrorMessage(e), 'error')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    setDateFrom('')
    setDateTo('')
    void load('', '')
  }, [store?.id])

  const saveOpening = async () => {
    if (!editing) return
    setSaving(true)
    try {
      await api.post('/stores/cashbox/', {
        code: editing.code,
        opening,
      })
      await load()
      setEditing(null)
      toast('تم تحديث الرصيد الافتتاحي', 'success')
    } catch (e) {
      toast(getErrorMessage(e), 'error')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">صندوق العملات</h1>
          <p className="mt-1 text-sm text-[var(--text-muted)]">
            الرصيد النقدي لكل عملة يتعامل بها المحل (وارد نقدي − صادر نقدي + افتتاحي)
          </p>
        </div>
        <Button variant="secondary" onClick={() => load()} disabled={loading}>
          <RefreshCw className={`h-4 w-4 ${loading ? 'animate-spin' : ''}`} />
          تحديث
        </Button>
      </div>

      <Card className="flex flex-wrap items-end gap-3 px-4 py-3">
        <div>
          <label className="mb-1 block text-xs text-[var(--text-muted)]">من</label>
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            className="rounded-xl border border-[var(--border)] bg-[var(--bg-card)] px-3 py-2 text-sm"
          />
        </div>
        <div>
          <label className="mb-1 block text-xs text-[var(--text-muted)]">إلى</label>
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            className="rounded-xl border border-[var(--border)] bg-[var(--bg-card)] px-3 py-2 text-sm"
          />
        </div>
        <Button onClick={() => load()} disabled={loading}>عرض الفترة</Button>
        <Button
          variant="secondary"
          onClick={() => {
            const from = weekStartIso()
            const to = todayIso()
            setDateFrom(from)
            setDateTo(to)
            void load(from, to)
          }}
          disabled={loading}
        >
          هذا الأسبوع
        </Button>
        <Button
          variant="secondary"
          onClick={() => {
            setDateFrom('')
            setDateTo('')
            void load('', '')
          }}
          disabled={loading}
        >
          الكل
        </Button>
        <p className="w-full text-xs text-[var(--text-muted)]">
          {ranged
            ? 'الجمع حسب الفترة المحددة. رصيد أول الفترة هو رصيد الصندوق قبل تاريخ البداية، ورصيد آخر الفترة بعد حركات الفترة.'
            : 'بدون تاريخ يظهر رصيد الصندوق الكامل حتى الآن. حدّد من وإلى لإغلاق أسبوعي أو لأي فترة.'}
        </p>
      </Card>

      {loading && !data ? (
        <p className="py-12 text-center text-[var(--text-muted)]">جاري التحميل...</p>
      ) : !data?.currencies?.length ? (
        <EmptyState
          icon={Banknote}
          title="لا توجد عملات مفعّلة"
          description="أضف عملات المتجر من الإعدادات أولاً"
        />
      ) : (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {data.currencies.map((c) => (
              <Card key={c.code}>
                <CardHeader>
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle className="flex items-center gap-2">
                      <Banknote className="h-5 w-5 text-[var(--primary)]" />
                      {c.code}
                      {c.is_base && (
                        <span className="text-xs font-normal text-[var(--text-muted)]">(أساسية)</span>
                      )}
                    </CardTitle>
                  </div>
                </CardHeader>
                <p className="text-3xl font-bold text-[var(--primary)]">
                  {formatMoney(c.balance, c.code)}
                </p>
                <div className="mt-4 space-y-1.5 text-sm">
                  <div className="flex justify-between">
                    <span className="text-[var(--text-muted)]">{ranged ? 'رصيد أول الفترة' : 'افتتاحي'}</span>
                    <span>{formatMoney(c.opening, c.code)}</span>
                  </div>
                  <div className="flex justify-between text-[var(--success)]">
                    <span>وارد نقدي</span>
                    <span>+{formatMoney(c.cash_in, c.code)}</span>
                  </div>
                  <div className="flex justify-between text-[var(--danger)]">
                    <span>صادر نقدي</span>
                    <span>−{formatMoney(c.cash_out, c.code)}</span>
                  </div>
                </div>
                <details className="mt-3 text-xs text-[var(--text-muted)]">
                  <summary className="cursor-pointer">التفصيل</summary>
                  <ul className="mt-2 space-y-1 pr-2">
                    <li className="flex justify-between"><span>مبيعات نقدية</span><span>{c.breakdown.cash_sales}</span></li>
                    <li className="flex justify-between"><span>دفعات فواتير</span><span>{c.breakdown.cash_sale_payments}</span></li>
                    <li className="flex justify-between"><span>صيانة نقدي</span><span>{c.breakdown.repair_cash}</span></li>
                    <li className="flex justify-between"><span>مصاريف</span><span>{c.breakdown.expenses}</span></li>
                    <li className="flex justify-between"><span>مشتريات</span><span>{c.breakdown.purchases}</span></li>
                    <li className="flex justify-between"><span>مرتجعات نقدية</span><span>{c.breakdown.refunds || '0'}</span></li>
                  </ul>
                  {c.payment_methods && c.payment_methods.length > 0 && (
                    <ul className="mt-2 space-y-1 border-t border-[var(--border)]/50 pt-2 pr-2">
                      {c.payment_methods.map((row) => (
                        <li key={row.method} className="flex justify-between gap-2">
                          <span>{row.label || row.method}</span>
                          <span>{formatMoney(row.total, c.code)}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </details>
                {store?.role?.code === 'owner' && !ranged && (
                  <Button
                    variant="secondary"
                    size="sm"
                    className="mt-4 w-full"
                    onClick={() => {
                      setEditing(c)
                      setOpening(c.opening)
                    }}
                  >
                    تعديل الرصيد الافتتاحي
                  </Button>
                )}
              </Card>
            ))}
          </div>
        </>
      )}

      <Modal open={Boolean(editing)} onClose={() => setEditing(null)} title={`رصيد افتتاحي — ${editing?.code || ''}`}>
        <div className="space-y-4">
          <Input
            label="الرصيد الافتتاحي"
            type="number"
            step="0.01"
            value={opening}
            onChange={(e) => setOpening(e.target.value)}
          />
          <Button onClick={saveOpening} loading={saving} className="w-full">
            حفظ
          </Button>
        </div>
      </Modal>
    </div>
  )
}
