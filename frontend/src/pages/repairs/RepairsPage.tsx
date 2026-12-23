import { useEffect, useMemo, useState } from 'react'
import { Wrench, Plus, ScanBarcode, Printer, Search } from 'lucide-react'
import { api, getErrorMessage } from '../../api/client'
import { extractList } from '../../lib/apiHelpers'
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Input'
import { Card, CardTitle } from '../../components/ui/Card'
import { Badge } from '../../components/ui/Badge'
import { Modal } from '../../components/ui/Modal'
import { BarcodeScannerModal } from '../../components/barcode/BarcodeScannerModal'
import { EmptyState } from '../../components/ui/EmptyState'
import { useToastStore } from '../../stores/toastStore'
import { normalizeImei } from '../../lib/productLookup'
import { useAuthStore } from '../../stores/authStore'
import { useCurrentStore } from '../../hooks/useCurrentStore'
import { formatMoney, formatDateShort } from '../../lib/utils'
import { normalizeDigits, parseLooseNumber } from '../../lib/digits'
import { printRepairReceipt } from '../../lib/repairReceipt'
import { getCachedCustomers } from '../../offline/cache'
import { enqueueOperation, newClientRequestId } from '../../offline/outbox'
import { useOnlineStatus } from '../../offline/useOfflineSync'
import type { Customer, RepairOrder } from '../../types'

const statusColors: Record<string, 'default' | 'primary' | 'warning' | 'success' | 'danger'> = {
  received: 'primary',
  diagnosing: 'warning',
  waiting_parts: 'warning',
  in_progress: 'primary',
  ready: 'success',
  delivered: 'success',
  cancelled: 'danger',
}

const ACTIVE_STATUSES = ['received', 'diagnosing', 'waiting_parts', 'in_progress', 'ready']

type ScopeFilter = 'active' | 'delivered' | 'cancelled' | 'all'
type DateFilter = 'any' | 'today' | 'week' | 'month'
type PayFilter = 'any' | 'due' | 'paid'
type SortFilter = 'newest' | 'oldest' | 'delivery' | 'due'

const SCOPE_FILTERS: { id: ScopeFilter; label: string; hint: string }[] = [
  { id: 'active', label: 'الأجهزة الحالية', hint: 'ما زالت في المحل' },
  { id: 'delivered', label: 'المسلّمة', hint: 'خرجت من المحل' },
  { id: 'cancelled', label: 'الملغاة', hint: 'تذاكر ملغاة' },
  { id: 'all', label: 'الكل', hint: 'كل التذاكر' },
]

const ACTIVE_STAGE_FILTERS: { id: string; label: string }[] = [
  { id: 'active', label: 'كل المراحل' },
  { id: 'received', label: 'مستلم' },
  { id: 'diagnosing', label: 'تشخيص' },
  { id: 'waiting_parts', label: 'بانتظار قطع' },
  { id: 'in_progress', label: 'قيد الإصلاح' },
  { id: 'ready', label: 'جاهز للتسليم' },
]

const STAGE_LABELS: Record<string, string> = {
  received: 'مستلم',
  diagnosing: 'تشخيص',
  waiting_parts: 'بانتظار قطع',
  in_progress: 'قيد الإصلاح',
  ready: 'جاهز للتسليم',
  delivered: 'تم التسليم',
  cancelled: 'ملغي',
}

function dueOf(order: RepairOrder) {
  return parseFloat(order.amount_due || String(Math.max(0, parseFloat(order.total_cost) - parseFloat(order.deposit_paid)))) || 0
}

function startOfDay(date: Date) {
  const copy = new Date(date)
  copy.setHours(0, 0, 0, 0)
  return copy
}

function isOverdue(order: RepairOrder) {
  if (!order.estimated_delivery || !ACTIVE_STATUSES.includes(order.status)) return false
  const expected = startOfDay(new Date(`${order.estimated_delivery}T00:00:00`))
  return expected.getTime() < startOfDay(new Date()).getTime()
}

function matchesDate(order: RepairOrder, filter: DateFilter) {
  if (filter === 'any') return true
  const received = new Date(order.received_at || order.created_at)
  if (Number.isNaN(received.getTime())) return false
  const today = startOfDay(new Date())
  if (filter === 'today') return received.getTime() >= today.getTime()
  if (filter === 'week') {
    const week = new Date(today)
    week.setDate(week.getDate() - 6)
    return received.getTime() >= week.getTime()
  }
  return received.getFullYear() === today.getFullYear() && received.getMonth() === today.getMonth()
}

function matchesScope(order: RepairOrder, scope: ScopeFilter, stage: string) {
  if (scope === 'all') return stage === 'active' || order.status === stage
  if (scope === 'active') {
    if (!ACTIVE_STATUSES.includes(order.status)) return false
    return stage === 'active' || order.status === stage
  }
  return order.status === scope
}

function matchesSearch(order: RepairOrder, query: string) {
  const q = normalizeDigits(query).trim().toLowerCase()
  if (!q) return true
  const haystack = [
    order.ticket_number,
    order.customer_name,
    order.customer_display,
    order.customer_phone,
    order.imei,
    order.device_brand,
    order.device_model,
    `${order.device_brand} ${order.device_model}`,
  ]
    .map((part) => normalizeDigits(part || '').toLowerCase())
    .join(' ')
  return haystack.includes(q)
}

const emptyForm = {
  customer: '',
  customer_name: '',
  customer_phone: '',
  device_brand: '',
  device_model: '',
  imei: '',
  issue_description: '',
  diagnosis: '',
  status: 'received',
  labor_cost: '0',
  parts_cost: '0',
  deposit_paid: '0',
  estimated_delivery: '',
  notes: '',
}

export function RepairsPage() {
  const currency = useAuthStore((s) => s.currentStore()?.currency)
  const store = useCurrentStore()
  const online = useOnlineStatus()
  const toast = useToastStore((s) => s.add)
  const [orders, setOrders] = useState<RepairOrder[]>([])
  const [customers, setCustomers] = useState<Customer[]>([])
  const [open, setOpen] = useState(false)
  const [editId, setEditId] = useState<number | null>(null)
  const [form, setForm] = useState(emptyForm)
  const [imeiScanOpen, setImeiScanOpen] = useState(false)
  const [scopeFilter, setScopeFilter] = useState<ScopeFilter>('active')
  const [stageFilter, setStageFilter] = useState('active')
  const [dateFilter, setDateFilter] = useState<DateFilter>('any')
  const [payFilter, setPayFilter] = useState<PayFilter>('any')
  const [overdueOnly, setOverdueOnly] = useState(false)
  const [sortFilter, setSortFilter] = useState<SortFilter>('newest')
  const [search, setSearch] = useState('')
  const [receiptOrder, setReceiptOrder] = useState<RepairOrder | null>(null)
  const [loading, setLoading] = useState(false)
  const [deliveryPay, setDeliveryPay] = useState('')
  const [deliveryPayMethod, setDeliveryPayMethod] = useState('cash')
  const [payAmount, setPayAmount] = useState('')
  const [payMethod, setPayMethod] = useState('cash')
  const [payLoading, setPayLoading] = useState(false)
  const [selectedOrder, setSelectedOrder] = useState<RepairOrder | null>(null)

  const load = () => {
    if (!navigator.onLine) {
      toast('عرض التذاكر المحفوظة على الخادم يتطلب اتصالاً — يمكنك فتح تذكرة جديدة دون اتصال', 'info')
      return
    }
    api
      .get<RepairOrder[] | { results: RepairOrder[] }>('/repairs/')
      .then(({ data }) => setOrders(extractList(data)))
      .catch((e) => toast(getErrorMessage(e), 'error'))
  }

  useEffect(() => {
    load()
    const loadCustomers = async () => {
      if (!navigator.onLine && store?.id) {
        const cached = await getCachedCustomers(store.id)
        setCustomers(
          cached.map((c) => ({
            id: c.id,
            name: c.name,
            phone: c.phone,
            email: '',
            debt: c.debt,
            is_active: c.is_active,
          })),
        )
        return
      }
      try {
        const { data } = await api.get<Customer[] | { results: Customer[] }>('/customers/')
        setCustomers(extractList(data))
      } catch {
        /* ignore */
      }
    }
    void loadCustomers()
  }, [store?.id])

  const openCreate = () => {
    setEditId(null)
    setSelectedOrder(null)
    setForm(emptyForm)
    setDeliveryPay('')
    setPayAmount('')
    setOpen(true)
  }

  const openEdit = (order: RepairOrder) => {
    setEditId(order.id)
    setSelectedOrder(order)
    setForm({
      customer: order.customer ? String(order.customer) : '',
      customer_name: order.customer_name,
      customer_phone: order.customer_phone,
      device_brand: order.device_brand,
      device_model: order.device_model,
      imei: order.imei,
      issue_description: order.issue_description,
      diagnosis: order.diagnosis,
      status: order.status,
      labor_cost: order.labor_cost,
      parts_cost: order.parts_cost,
      deposit_paid: order.deposit_paid,
      estimated_delivery: order.estimated_delivery || '',
      notes: order.notes,
    })
    const due = parseFloat(order.amount_due || '0') || Math.max(0, parseFloat(order.total_cost) - parseFloat(order.deposit_paid))
    setDeliveryPay(due > 0 ? String(due) : '')
    setPayAmount(due > 0 ? String(due) : '')
    setOpen(true)
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!navigator.onLine && form.status === 'delivered') {
      toast('تسليم التذكرة يتطلب اتصالاً (يؤثر على دين العميل)', 'error')
      return
    }
    setLoading(true)
    const payload: Record<string, unknown> = {
      ...form,
      customer: form.customer ? parseInt(form.customer, 10) : null,
      labor_cost: form.labor_cost || '0',
      parts_cost: form.parts_cost || '0',
      deposit_paid: form.deposit_paid || '0',
      estimated_delivery: form.estimated_delivery || null,
    }
    if (editId && form.status === 'delivered' && deliveryPay && parseLooseNumber(deliveryPay) > 0) {
      payload.delivery_payment_amount = deliveryPay
      payload.delivery_payment_method = deliveryPayMethod
    }
    const clientRequestId = newClientRequestId()
    try {
      if (!navigator.onLine) {
        if (!store?.id) {
          toast('لا يمكن حفظ الصيانة دون متجر', 'error')
          return
        }
        if (editId) {
          await enqueueOperation({
            storeId: store.id,
            operation: 'repair.patch',
            method: 'PATCH',
            path: `/repairs/${editId}/`,
            payload,
            localLabel: `صيانة #${editId}`,
            clientRequestId,
          })
          setOrders((prev) =>
            prev.map((o) =>
              o.id === editId
                ? {
                    ...o,
                    ...payload,
                    customer: payload.customer as number | null,
                    labor_cost: String(payload.labor_cost),
                    parts_cost: String(payload.parts_cost),
                    deposit_paid: String(payload.deposit_paid),
                    total_cost: String(
                      (parseFloat(String(payload.labor_cost)) || 0) +
                        (parseFloat(String(payload.parts_cost)) || 0),
                    ),
                    status_display: form.status,
                  }
                : o,
            ),
          )
          toast('حُفظ التعديل محلياً — سيُزامَن عند الاتصال', 'success')
        } else {
          const entry = await enqueueOperation({
            storeId: store.id,
            operation: 'repair.create',
            method: 'POST',
            path: '/repairs/',
            payload,
            localLabel: `صيانة OFF-${clientRequestId.slice(0, 8).toUpperCase()}`,
            clientRequestId,
          })
          const local: RepairOrder = {
            id: -Date.now(),
            ticket_number: entry.localLabel,
            customer: payload.customer as number | null,
            customer_name: form.customer_name,
            customer_phone: form.customer_phone,
            customer_display: form.customer_name || '—',
            device_brand: form.device_brand,
            device_model: form.device_model,
            imei: form.imei,
            issue_description: form.issue_description,
            diagnosis: form.diagnosis,
            status: form.status,
            status_display: 'مستلم (محلي)',
            labor_cost: String(payload.labor_cost),
            parts_cost: String(payload.parts_cost),
            total_cost: String(
              (parseFloat(String(payload.labor_cost)) || 0) +
                (parseFloat(String(payload.parts_cost)) || 0),
            ),
            deposit_paid: String(payload.deposit_paid),
            assigned_to: null,
            assigned_to_name: '—',
            estimated_delivery: form.estimated_delivery || null,
            notes: form.notes,
            received_at: new Date().toISOString(),
            completed_at: null,
            created_at: new Date().toISOString(),
          }
          setOrders((prev) => [local, ...prev])
          setReceiptOrder(local)
          toast(`حُفظت التذكرة محلياً ${entry.localLabel}`, 'success')
        }
        setOpen(false)
        return
      }

      if (editId) await api.patch(`/repairs/${editId}/`, payload)
      else {
        const { data } = await api.post<RepairOrder>('/repairs/', { ...payload, client_request_id: clientRequestId })
        setReceiptOrder(data)
        setScopeFilter('active')
        setStageFilter('active')
        setSearch('')
      }
      toast(editId ? 'تم التحديث' : 'تم فتح تذكرة صيانة', 'success')
      setOpen(false)
      load()
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setLoading(false)
    }
  }

  const submitRepairPayment = async () => {
    if (!editId) return
    const amount = parseLooseNumber(payAmount)
    if (!amount || amount <= 0) {
      toast('أدخل مبلغاً صحيحاً', 'error')
      return
    }
    setPayLoading(true)
    try {
      const { data } = await api.post<RepairOrder>(`/repairs/${editId}/record-payment/`, {
        amount,
        method: payMethod,
      })
      setSelectedOrder(data)
      setForm((f) => ({ ...f, deposit_paid: data.deposit_paid }))
      setPayAmount(data.amount_due || '0')
      toast('تم تسجيل الدفعة', 'success')
      load()
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setPayLoading(false)
    }
  }

  const formTotal =
    (parseFloat(form.labor_cost) || 0) + (parseFloat(form.parts_cost) || 0)
  const formDue = Math.max(0, formTotal - (parseFloat(form.deposit_paid) || 0))
  const ticketCurrency = selectedOrder?.currency || currency

  const searching = search.trim().length > 0

  const scopedOrders = useMemo(
    () => orders.filter((order) => matchesSearch(order, search) && matchesDate(order, dateFilter) && (
      payFilter === 'any' || (payFilter === 'due' ? dueOf(order) > 0 : dueOf(order) <= 0)
    ) && (!overdueOnly || isOverdue(order))),
    [orders, search, dateFilter, payFilter, overdueOnly],
  )

  const scopeCounts = useMemo(() => {
    const next: Record<string, number> = {}
    for (const scope of SCOPE_FILTERS) {
      next[scope.id] = scopedOrders.filter((order) => matchesScope(order, scope.id, 'active')).length
    }
    return next
  }, [scopedOrders])

  const stageOptions = useMemo(() => {
    const stages = scopeFilter === 'all'
      ? [...ACTIVE_STAGE_FILTERS, { id: 'delivered', label: STAGE_LABELS.delivered }, { id: 'cancelled', label: STAGE_LABELS.cancelled }]
      : ACTIVE_STAGE_FILTERS
    return stages.map((stage) => ({
      ...stage,
      count: scopedOrders.filter((order) => matchesScope(order, scopeFilter === 'all' ? 'all' : 'active', stage.id)).length,
    }))
  }, [scopedOrders, scopeFilter])

  const visibleOrders = useMemo(() => {
    const list = scopedOrders.filter((order) => matchesScope(order, scopeFilter, stageFilter))
    return [...list].sort((a, b) => {
      if (sortFilter === 'oldest') return new Date(a.received_at).getTime() - new Date(b.received_at).getTime()
      if (sortFilter === 'due') return dueOf(b) - dueOf(a)
      if (sortFilter === 'delivery') {
        const ad = a.estimated_delivery || '9999-12-31'
        const bd = b.estimated_delivery || '9999-12-31'
        return ad.localeCompare(bd)
      }
      return new Date(b.received_at).getTime() - new Date(a.received_at).getTime()
    })
  }, [scopedOrders, scopeFilter, stageFilter, sortFilter])

  const hiddenMatches = searching
    ? orders.filter((order) => matchesSearch(order, search) && !matchesScope(order, scopeFilter, stageFilter)).length
    : 0

  const extraFiltersActive = dateFilter !== 'any' || payFilter !== 'any' || overdueOnly || sortFilter !== 'newest'
  const overdueCount = orders.filter((order) => isOverdue(order) && matchesSearch(order, search)).length

  const selectScope = (scope: ScopeFilter) => {
    setScopeFilter(scope)
    setStageFilter('active')
  }

  const resetFilters = () => {
    setScopeFilter('active')
    setStageFilter('active')
    setDateFilter('any')
    setPayFilter('any')
    setOverdueOnly(false)
    setSortFilter('newest')
    setSearch('')
  }

  const moneyStats = useMemo(() => {
    const totals = new Map<string, { total: number; due: number }>()
    for (const order of visibleOrders) {
      if (order.status === 'cancelled' && scopeFilter !== 'cancelled') continue
      const code = order.currency || currency || ''
      const current = totals.get(code) || { total: 0, due: 0 }
      current.total += parseFloat(order.total_cost) || 0
      current.due += dueOf(order)
      totals.set(code, current)
    }
    return [...totals.entries()]
  }, [visibleOrders, currency, scopeFilter])

  const printReceipt = (order: RepairOrder, paper: 'receipt' | 'a4' = 'receipt') => {
    printRepairReceipt(order, store, (msg) => toast(msg, 'error'), paper)
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-bold">الصيانة والإصلاح</h1>
          {!online && (
            <span className="rounded-lg border border-orange-500/40 bg-orange-500/10 px-2.5 py-1 text-xs">
              غير متصل
            </span>
          )}
        </div>
        <Button onClick={openCreate}>
          <Plus className="h-4 w-4" />
          تذكرة جديدة
        </Button>
      </div>

      <Card className="space-y-2.5 !p-3">
        <div className="grid grid-cols-4 gap-1.5">
          {SCOPE_FILTERS.map((scope) => {
            const selected = scopeFilter === scope.id
            return (
              <button
                key={scope.id}
                type="button"
                title={scope.hint}
                onClick={() => selectScope(scope.id)}
                className={`rounded-lg border px-1.5 py-1.5 text-center transition-colors ${
                  selected
                    ? 'border-[var(--primary)] bg-[var(--primary)]/10'
                    : 'border-[var(--border)] bg-[var(--bg-muted)] hover:border-[var(--primary)]/40'
                }`}
              >
                <div className={`text-lg font-bold leading-none ${selected ? 'text-[var(--primary)]' : 'text-[var(--text)]'}`}>
                  {scopeCounts[scope.id] ?? 0}
                </div>
                <div className={`mt-1 truncate text-[11px] font-medium ${selected ? 'text-[var(--primary)]' : 'text-[var(--text-muted)]'}`}>
                  {scope.label}
                </div>
              </button>
            )
          })}
        </div>

        <div className="grid grid-cols-2 gap-1.5 text-xs">
          <div className="rounded-lg bg-[var(--bg-muted)] px-2.5 py-1.5">
            <div className="text-[var(--text-muted)]">إجمالي الأجهزة المعروضة</div>
            {moneyStats.length === 0 ? (
              <div className="font-semibold">{formatMoney('0', currency)}</div>
            ) : moneyStats.map(([code, stats]) => (
              <div key={code} className="font-semibold text-[var(--primary)]">{formatMoney(String(stats.total), code || currency)}</div>
            ))}
          </div>
          <div className="rounded-lg bg-[var(--bg-muted)] px-2.5 py-1.5">
            <div className="text-[var(--text-muted)]">المتبقي على الأجهزة المعروضة</div>
            {moneyStats.length === 0 ? (
              <div className="font-semibold">{formatMoney('0', currency)}</div>
            ) : moneyStats.map(([code, stats]) => (
              <div key={code} className={`font-semibold ${stats.due > 0 ? 'text-[var(--danger)]' : 'text-[var(--text)]'}`}>
                {formatMoney(String(stats.due), code || currency)}
              </div>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2 lg:grid-cols-[1.6fr_1fr_1fr_1fr_1fr]">
          <div className="relative col-span-2 lg:col-span-1">
            <Search className="pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--text-muted)]" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="رقم الإيصال، العميل، الهاتف، أو IMEI"
              className="w-full rounded-xl border border-[var(--border)] bg-[var(--bg-card)] py-2 pr-10 pl-3 text-sm text-[var(--text)]"
            />
          </div>
          <select
            aria-label="مرحلة الإصلاح"
            value={stageFilter}
            onChange={(e) => setStageFilter(e.target.value)}
            disabled={scopeFilter === 'delivered' || scopeFilter === 'cancelled'}
            className="rounded-xl border border-[var(--border)] bg-[var(--bg-card)] px-2.5 py-2 text-sm text-[var(--text)] disabled:opacity-50"
          >
            {(scopeFilter === 'delivered' || scopeFilter === 'cancelled'
              ? [{ id: 'active', label: STAGE_LABELS[scopeFilter], count: scopeCounts[scopeFilter] ?? 0 }]
              : stageOptions
            ).map((stage) => (
              <option key={stage.id} value={stage.id}>
                {stage.label} ({stage.count})
              </option>
            ))}
          </select>
          <select
            aria-label="فترة الاستلام"
            value={dateFilter}
            onChange={(e) => setDateFilter(e.target.value as DateFilter)}
            className="rounded-xl border border-[var(--border)] bg-[var(--bg-card)] px-2.5 py-2 text-sm text-[var(--text)]"
          >
            <option value="any">كل الفترات</option>
            <option value="today">استلام اليوم</option>
            <option value="week">آخر 7 أيام</option>
            <option value="month">هذا الشهر</option>
          </select>
          <select
            aria-label="حالة الدفع"
            value={payFilter}
            onChange={(e) => setPayFilter(e.target.value as PayFilter)}
            className="rounded-xl border border-[var(--border)] bg-[var(--bg-card)] px-2.5 py-2 text-sm text-[var(--text)]"
          >
            <option value="any">كل حالات الدفع</option>
            <option value="due">عليها متبقي</option>
            <option value="paid">مدفوعة بالكامل</option>
          </select>
          <select
            aria-label="الترتيب"
            value={sortFilter}
            onChange={(e) => setSortFilter(e.target.value as SortFilter)}
            className="rounded-xl border border-[var(--border)] bg-[var(--bg-card)] px-2.5 py-2 text-sm text-[var(--text)]"
          >
            <option value="newest">الأحدث أولاً</option>
            <option value="oldest">الأقدم أولاً</option>
            <option value="delivery">الأقرب للتسليم</option>
            <option value="due">الأعلى متبقي</option>
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-sm">
          <button
            type="button"
            onClick={() => setOverdueOnly((v) => !v)}
            className={`rounded-full border px-3 py-1.5 ${
              overdueOnly
                ? 'border-red-500 bg-red-500/10 text-red-600'
                : 'border-[var(--border)] text-[var(--text-muted)]'
            }`}
          >
            متأخرة عن موعد التسليم ({overdueCount})
          </button>
          {(extraFiltersActive || searching || scopeFilter !== 'active' || stageFilter !== 'active') && (
            <button type="button" onClick={resetFilters} className="text-[var(--primary)] hover:underline">
              إعادة ضبط الفلتر
            </button>
          )}
          <span className="mr-auto text-xs text-[var(--text-muted)]">
            {visibleOrders.length} نتيجة
            {scopeFilter === 'active' ? ' — المسلّمة والملغاة مخفية' : ''}
          </span>
        </div>

        {hiddenMatches > 0 && (
          <button
            type="button"
            onClick={() => selectScope('all')}
            className="text-sm text-[var(--primary)] hover:underline"
          >
            يوجد {hiddenMatches} نتيجة مطابقة خارج هذا القسم. اعرضها في الكل.
          </button>
        )}
      </Card>

      {visibleOrders.length === 0 ? (
        <EmptyState
          icon={Wrench}
          title={searching ? 'لا يوجد إيصال مطابق' : 'لا توجد تذاكر في هذا التصنيف'}
          action={<Button onClick={openCreate}>فتح تذكرة</Button>}
        />
      ) : (
        <div className="grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-4">
          {visibleOrders.map((o) => {
            const due = dueOf(o)
            return (
            <Card key={o.id} className="flex min-w-0 cursor-pointer flex-col !rounded-xl !p-2 hover:border-[var(--primary)]/40" onClick={() => openEdit(o)}>
              <div className="flex flex-wrap items-center justify-between gap-1">
                <CardTitle className="truncate font-mono text-xs sm:text-sm">{o.ticket_number}</CardTitle>
                <Badge variant={statusColors[o.status] || 'default'} className="max-w-full truncate !px-1.5 text-[10px] sm:text-[11px]">{o.status_display}</Badge>
              </div>
              <p className="mt-1 truncate text-xs font-semibold sm:text-sm">{o.device_brand} {o.device_model}</p>
              <p className="mt-0.5 truncate text-[11px] text-[var(--text-muted)]">{o.customer_display}</p>
              <p dir="ltr" className="truncate text-right text-[11px] text-[var(--text-muted)]">{o.customer_phone}</p>
              {o.issue_description && (
                <p className="mt-0.5 line-clamp-1 text-[11px]">{o.issue_description}</p>
              )}
              <div className="mt-1.5 flex flex-col gap-0.5 border-t border-[var(--border)] pt-1.5 text-[11px]">
                <div className="flex flex-wrap items-center justify-between gap-x-1">
                  <span className="font-semibold text-[var(--primary)]">{formatMoney(o.total_cost, o.currency || currency)}</span>
                  <span dir="ltr" className="text-[var(--text-muted)]">{formatDateShort(o.received_at)}</span>
                </div>
                {due > 0 && (
                  <span className="truncate font-medium text-[var(--danger)]">
                    متبقي: {formatMoney(o.amount_due || String(due), o.currency || currency)}
                  </span>
                )}
              </div>
              <div className="mt-1.5 flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                <Button type="button" variant="secondary" size="sm" className="flex-1 !px-1.5 !py-0.5 text-[11px]" onClick={() => printReceipt(o, 'receipt')}>
                  <Printer className="h-3 w-3" />
                  إيصال
                </Button>
                <Button type="button" variant="ghost" size="sm" className="!px-1.5 !py-0.5 text-[11px]" onClick={() => printReceipt(o, 'a4')}>
                  A4
                </Button>
              </div>
              {isOverdue(o) && (
                <p className="mt-1 text-[10px] font-medium text-[var(--danger)]">متأخر عن التسليم</p>
              )}
            </Card>
            )
          })}
        </div>
      )}

      <Modal open={open} onClose={() => setOpen(false)} title={editId ? 'تعديل تذكرة' : 'تذكرة صيانة جديدة'} size="lg">
        <form onSubmit={handleSubmit} className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2">
            <label className="text-sm font-medium">عميل مسجّل</label>
            <select
              value={form.customer}
              onChange={(e) => {
                const c = customers.find((x) => x.id === parseInt(e.target.value, 10))
                setForm({
                  ...form,
                  customer: e.target.value,
                  customer_name: c?.name || form.customer_name,
                  customer_phone: c?.phone || form.customer_phone,
                })
              }}
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg-card)] px-4 py-2.5 text-[var(--text)]"
            >
              <option value="">بدون / عميل جديد</option>
              {customers.map((c) => (
                <option key={c.id} value={c.id}>{c.name} — {c.phone}</option>
              ))}
            </select>
          </div>
          <Input label="اسم العميل" value={form.customer_name} onChange={(e) => setForm({ ...form, customer_name: e.target.value })} />
          <Input label="جوال العميل" value={form.customer_phone} onChange={(e) => setForm({ ...form, customer_phone: e.target.value })} />
          <Input label="ماركة الجهاز" value={form.device_brand} onChange={(e) => setForm({ ...form, device_brand: e.target.value })} />
          <Input label="موديل الجهاز" value={form.device_model} onChange={(e) => setForm({ ...form, device_model: e.target.value })} />
          <div className="space-y-1.5 sm:col-span-2">
            <label className="block text-sm font-medium text-[var(--text)]">IMEI</label>
            <div className="flex gap-2">
              <Input
                value={form.imei}
                onChange={(e) => setForm({ ...form, imei: e.target.value })}
                className="flex-1"
                lang="en"
              />
              <Button
                type="button"
                variant="secondary"
                className="shrink-0 px-3"
                onClick={() => setImeiScanOpen(true)}
                aria-label="مسح IMEI بالكاميرا"
                title="مسح IMEI بالكاميرا"
              >
                <ScanBarcode className="h-5 w-5" />
              </Button>
            </div>
          </div>
          <div className="sm:col-span-2">
            <label className="text-sm font-medium">وصف العطل</label>
            <textarea
              value={form.issue_description}
              onChange={(e) => setForm({ ...form, issue_description: e.target.value })}
              required
              rows={3}
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg-card)] px-4 py-2.5"
            />
          </div>
          {editId && (
            <>
              <div className="sm:col-span-2">
                <label className="text-sm font-medium">التشخيص</label>
                <textarea
                  value={form.diagnosis}
                  onChange={(e) => setForm({ ...form, diagnosis: e.target.value })}
                  rows={2}
                  className="mt-1 w-full rounded-xl border border-[var(--border)] px-4 py-2.5"
                />
              </div>
              <div>
                <label className="text-sm font-medium">الحالة</label>
                <select
                  value={form.status}
                  onChange={(e) => setForm({ ...form, status: e.target.value })}
                  className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg-card)] px-4 py-2.5 text-[var(--text)]"
                >
                  <option value="received">مستلم</option>
                  <option value="diagnosing">تشخيص</option>
                  <option value="waiting_parts">بانتظار قطع</option>
                  <option value="in_progress">قيد الإصلاح</option>
                  <option value="ready">جاهز للتسليم</option>
                  <option value="delivered">تم التسليم</option>
                  <option value="cancelled">ملغي</option>
                </select>
              </div>
              <Input label="تاريخ التسليم المتوقع" type="date" value={form.estimated_delivery} onChange={(e) => setForm({ ...form, estimated_delivery: e.target.value })} />
            </>
          )}
          <Input label="أجرة اليد" type="number" step="0.01" value={form.labor_cost} onChange={(e) => setForm({ ...form, labor_cost: e.target.value })} />
          <Input label="تكلفة القطع" type="number" step="0.01" value={form.parts_cost} onChange={(e) => setForm({ ...form, parts_cost: e.target.value })} />
          <Input label="العربون / المدفوع" type="number" step="0.01" value={form.deposit_paid} onChange={(e) => setForm({ ...form, deposit_paid: e.target.value })} />
          <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-muted)] px-4 py-3 text-sm">
            <div className="flex justify-between"><span>الإجمالي</span><span className="font-semibold">{formatMoney(formTotal, ticketCurrency)}</span></div>
            <div className="mt-1 flex justify-between text-[var(--danger)]"><span>المتبقي</span><span className="font-semibold">{formatMoney(formDue, ticketCurrency)}</span></div>
          </div>
          {editId && form.status === 'delivered' && formDue > 0 && (
            <>
              <Input
                label="تحصيل عند التسليم"
                type="number"
                step="0.01"
                value={deliveryPay}
                onChange={(e) => setDeliveryPay(e.target.value)}
              />
              <div>
                <label className="text-sm font-medium">طريقة التحصيل</label>
                <select
                  value={deliveryPayMethod}
                  onChange={(e) => setDeliveryPayMethod(e.target.value)}
                  className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg-card)] px-4 py-2.5 text-[var(--text)]"
                >
                  <option value="cash">نقدي</option>
                  <option value="electronic">إلكتروني</option>
                </select>
              </div>
            </>
          )}
          <Input label="ملاحظات" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} className="sm:col-span-2" />
          {editId && formDue > 0 && form.status !== 'cancelled' && online && (
            <div className="sm:col-span-2 space-y-3 rounded-xl border border-[var(--border)] p-4">
              <p className="text-sm font-medium">تسجيل دفعة على التذكرة</p>
              <div className="grid gap-3 sm:grid-cols-3">
                <Input label="المبلغ" type="number" step="0.01" value={payAmount} onChange={(e) => setPayAmount(e.target.value)} />
                <div>
                  <label className="text-sm font-medium">الطريقة</label>
                  <select
                    value={payMethod}
                    onChange={(e) => setPayMethod(e.target.value)}
                    className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg-card)] px-4 py-2.5 text-[var(--text)]"
                  >
                    <option value="cash">نقدي</option>
                    <option value="electronic">إلكتروني</option>
                  </select>
                </div>
                <Button type="button" onClick={submitRepairPayment} loading={payLoading} className="self-end">
                  تسجيل الدفعة
                </Button>
              </div>
            </div>
          )}
          <Button type="submit" loading={loading} className="sm:col-span-2">
            {editId ? 'حفظ التعديلات' : 'فتح التذكرة'}
          </Button>
          {editId && selectedOrder && (
            <div className="flex flex-wrap gap-2 sm:col-span-2">
              <Button type="button" variant="secondary" className="flex-1" onClick={() => printReceipt(selectedOrder, 'receipt')}>
                <Printer className="h-4 w-4" />
                طباعة الإيصال
              </Button>
              <Button type="button" variant="ghost" onClick={() => printReceipt(selectedOrder, 'a4')}>
                إيصال A4
              </Button>
            </div>
          )}
        </form>
      </Modal>
      <Modal open={Boolean(receiptOrder)} onClose={() => setReceiptOrder(null)} title="إيصال استلام الصيانة">
        {receiptOrder && (
          <div className="space-y-4">
            <p className="text-sm text-[var(--text-muted)]">
              تم فتح الإيصال <span className="font-mono font-semibold text-[var(--text)]">{receiptOrder.ticket_number}</span>.
              اطبعه وسلّمه للزبون، وبرقم الإيصال تظهر بيانات الجهاز وحالته.
            </p>
            <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-muted)] px-4 py-3 text-sm space-y-1">
              <div>{receiptOrder.device_brand} {receiptOrder.device_model}</div>
              {receiptOrder.imei && <div>IMEI: {receiptOrder.imei}</div>}
              <div>الحالة: {receiptOrder.status_display}</div>
            </div>
            <div className="flex flex-wrap gap-2">
              <Button type="button" className="flex-1" onClick={() => printReceipt(receiptOrder, 'receipt')}>
                <Printer className="h-4 w-4" />
                طباعة الإيصال
              </Button>
              <Button type="button" variant="secondary" onClick={() => printReceipt(receiptOrder, 'a4')}>
                إيصال A4
              </Button>
              <Button type="button" variant="ghost" onClick={() => setReceiptOrder(null)}>
                لاحقاً
              </Button>
            </div>
          </div>
        )}
      </Modal>
      <BarcodeScannerModal
        open={imeiScanOpen}
        onClose={() => setImeiScanOpen(false)}
        onScan={(code) => {
          setForm((f) => ({ ...f, imei: normalizeImei(code) }))
          toast('تم قراءة IMEI', 'success')
        }}
        title="مسح IMEI بالكاميرا"
        hint="وجّه الكاميرا نحو ملصق IMEI على الجهاز (أو QR الخاص بالجهاز)."
      />
    </div>
  )
}
