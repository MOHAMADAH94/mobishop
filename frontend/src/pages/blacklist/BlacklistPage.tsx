import { useCallback, useEffect, useRef, useState } from 'react'
import { AlertTriangle, Plus, Search, ShieldAlert, Trash2 } from 'lucide-react'
import { api, getErrorMessage } from '../../api/client'
import { Badge } from '../../components/ui/Badge'
import { Button } from '../../components/ui/Button'
import { Card } from '../../components/ui/Card'
import { ConfirmModal } from '../../components/ui/ConfirmModal'
import { EmptyState } from '../../components/ui/EmptyState'
import { Input } from '../../components/ui/Input'
import { Modal } from '../../components/ui/Modal'
import { useCurrentStore } from '../../hooks/useCurrentStore'
import { extractList } from '../../lib/apiHelpers'
import { normalizeImei } from '../../lib/productLookup'
import { useAuthStore } from '../../stores/authStore'
import { useToastStore } from '../../stores/toastStore'
import type { BlacklistedDevice, BlacklistSearchResult } from '../../types'

export function BlacklistPage() {
  const store = useCurrentStore()
  const refreshStores = useAuthStore((s) => s.refreshStores)
  const toast = useToastStore((s) => s.add)
  const syncedRef = useRef(false)
  const [syncing, setSyncing] = useState(true)
  const [myReports, setMyReports] = useState<BlacklistedDevice[]>([])
  const [listLoading, setListLoading] = useState(false)
  const [searchImei, setSearchImei] = useState('')
  const [searchResult, setSearchResult] = useState<BlacklistSearchResult | null>(null)
  const [searching, setSearching] = useState(false)
  const [addOpen, setAddOpen] = useState(false)
  const [form, setForm] = useState({ phone_model: '', imei: '' })
  const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState<BlacklistedDevice | null>(null)

  const featureEnabled = Boolean(store?.blacklist_enabled)
  const storeId = store?.id

  useEffect(() => {
    if (syncedRef.current) return
    syncedRef.current = true
    refreshStores()
      .catch(() => {})
      .finally(() => setSyncing(false))
  }, [refreshStores])

  const loadMyReports = useCallback(() => {
    if (!featureEnabled || !storeId) return
    setListLoading(true)
    api
      .get<BlacklistedDevice[] | { results: BlacklistedDevice[] }>('/blacklist/')
      .then(({ data }) => setMyReports(extractList(data)))
      .catch((err) => toast(getErrorMessage(err), 'error'))
      .finally(() => setListLoading(false))
  }, [featureEnabled, storeId, toast])

  useEffect(() => {
    loadMyReports()
  }, [loadMyReports])

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault()
    const imei = normalizeImei(searchImei)
    if (imei.replace(/\D/g, '').length < 14) {
      toast('أدخل IMEI صالحاً (14–17 رقماً)', 'error')
      return
    }
    setSearching(true)
    setSearchResult(null)
    try {
      const { data } = await api.get<BlacklistSearchResult>('/blacklist/search/', {
        params: { imei },
      })
      setSearchResult(data)
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setSearching(false)
    }
  }

  const openAdd = () => {
    setForm({ phone_model: '', imei: searchResult?.imei || normalizeImei(searchImei) || '' })
    setAddOpen(true)
  }

  const handleAdd = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    try {
      await api.post('/blacklist/', {
        phone_model: form.phone_model.trim(),
        imei: normalizeImei(form.imei),
      })
      toast('تم تسجيل الجهاز في القائمة السوداء المشتركة', 'success')
      setAddOpen(false)
      setForm({ phone_model: '', imei: '' })
      loadMyReports()
      if (searchResult?.imei) {
        const { data } = await api.get<BlacklistSearchResult>('/blacklist/search/', {
          params: { imei: searchResult.imei },
        })
        setSearchResult(data)
      }
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setSaving(false)
    }
  }

  const handleDelete = async () => {
    if (!deleting) return
    try {
      await api.delete(`/blacklist/${deleting.id}/`)
      toast('تم حذف البلاغ', 'success')
      setDeleting(null)
      loadMyReports()
      if (searchResult?.device?.id === deleting.id) {
        setSearchResult({
          found: false,
          imei: deleting.imei,
          message: 'الجهاز غير مسجّل في القائمة السوداء.',
        })
      }
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    }
  }

  if (syncing) {
    return (
      <div className="flex justify-center py-16">
        <div className="h-10 w-10 animate-spin rounded-full border-4 border-[var(--primary)]/30 border-t-[var(--primary)]" />
      </div>
    )
  }

  if (!featureEnabled) {
    return (
      <div className="mx-auto max-w-lg py-16 text-center">
        <ShieldAlert className="mx-auto mb-4 h-12 w-12 text-[var(--text-muted)]" />
        <h1 className="text-xl font-bold">القائمة السوداء غير مفعّلة</h1>
        <p className="mt-2 text-sm text-[var(--text-muted)]">
          هذه الميزة تُفعَّل من إدارة المنصة  لكل متجر على حدة .
        </p>
        {store && (
          <p className="mt-3 rounded-xl bg-[var(--bg-muted)] px-4 py-3 text-sm">
            المتجر الحالي: <strong>{store.name}</strong>
            <span className="mt-1 block text-xs text-[var(--text-muted)]">
              فعّل «Blacklist enabled» لهذا المتجر في Admin ثم اضغط «حفظ».
            </span>
          </p>
        )}
        <Button type="button" className="mt-6" variant="secondary" onClick={() => refreshStores()}>
          تحديث الحالة
        </Button>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold">القائمة السوداء</h1>
          <p className="mt-1 text-sm text-[var(--text-muted)]">
            قاعدة مشتركة بين جميع المتاجر للتبليغ عن الأجهزة المشبوهة عبر IMEI 1  — لتجنّب التعامل بها.
          </p>
        </div>
        <Button type="button" onClick={openAdd}>
          <Plus className="h-4 w-4" />
          تبليغ عن جهاز
        </Button>
      </div>

      <Card className="space-y-4">
        <h2 className="text-lg font-semibold">البحث برقم IMEI</h2>
        <form onSubmit={handleSearch} className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex-1">
            <Input
              label="IMEI 1"
              dir="ltr"
              inputMode="numeric"
              placeholder="356938035643809"
              value={searchImei}
              onChange={(e) => setSearchImei(e.target.value)}
            />
          </div>
          <Button type="submit" loading={searching} className="sm:mb-0.5">
            <Search className="h-4 w-4" />
            بحث
          </Button>
        </form>

        {searchResult && (
          <div
            className={`rounded-xl border px-4 py-3 ${
              searchResult.found
                ? 'border-red-500/40 bg-red-500/10'
                : 'border-emerald-500/30 bg-emerald-500/10'
            }`}
          >
            <div className="flex items-start gap-3">
              {searchResult.found ? (
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-red-600" />
              ) : (
                <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-emerald-600" />
              )}
              <div className="min-w-0 space-y-1">
                <p className="font-medium">{searchResult.message}</p>
                <p className="font-mono text-sm dir-ltr" dir="ltr">
                  IMEI: {searchResult.imei}
                </p>
                {searchResult.device && (
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
                    <Badge variant="danger">{searchResult.device.phone_model}</Badge>
                    <span className="text-[var(--text-muted)]">
                      أُبلِغ من: {searchResult.device.store_name}
                    </span>
                    <span className="text-[var(--text-muted)]">
                      {new Date(searchResult.device.created_at).toLocaleDateString('ar')}
                    </span>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </Card>

      <Card className="space-y-4">
        <h2 className="text-lg font-semibold">بلاغات متجرك</h2>
        {listLoading ? (
          <div className="flex justify-center py-10">
            <div className="h-8 w-8 animate-spin rounded-full border-4 border-[var(--primary)]/30 border-t-[var(--primary)]" />
          </div>
        ) : myReports.length === 0 ? (
          <EmptyState
            icon={ShieldAlert}
            title="لا توجد بلاغات بعد"
            description="عند استلام جهاز مشبوه، سجّل نوعه وIMEI الأول ليظهر لجميع المتاجر المشتركة."
            action={
              <Button type="button" onClick={openAdd}>
                <Plus className="h-4 w-4" />
                إضافة بلاغ
              </Button>
            }
          />
        ) : (
          <ul className="divide-y divide-[var(--border)]">
            {myReports.map((row) => (
              <li key={row.id} className="flex items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="font-medium">{row.phone_model}</p>
                  <p className="font-mono text-sm text-[var(--text-muted)]" dir="ltr">
                    {row.imei}
                  </p>
                  <p className="mt-0.5 text-xs text-[var(--text-muted)]">
                    {new Date(row.created_at).toLocaleString('ar')} · {row.reported_by_username}
                  </p>
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="text-[var(--danger)]"
                  onClick={() => setDeleting(row)}
                  aria-label="حذف البلاغ"
                >
                  <Trash2 className="h-4 w-4" />
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Modal open={addOpen} onClose={() => setAddOpen(false)} title="تبليغ عن جهاز مشبوه">
        <form onSubmit={handleAdd} className="space-y-4">
          <p className="text-sm text-[var(--text-muted)]">
            يُسمح فقط بنوع الجوال ورقم الـ IMEI الأول. البلاغ يظهر لجميع المتاجر المفعّلة.
          </p>
          <Input
            label="نوع الجوال"
            placeholder="مثال: iPhone 14 Pro أو Galaxy S23"
            value={form.phone_model}
            onChange={(e) => setForm((f) => ({ ...f, phone_model: e.target.value }))}
            required
          />
          <Input
            label="IMEI الأول"
            dir="ltr"
            inputMode="numeric"
            placeholder="356938035643809"
            value={form.imei}
            onChange={(e) => setForm((f) => ({ ...f, imei: e.target.value }))}
            required
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="secondary" onClick={() => setAddOpen(false)}>
              إلغاء
            </Button>
            <Button type="submit" loading={saving}>
              تسجيل البلاغ
            </Button>
          </div>
        </form>
      </Modal>

      <ConfirmModal
        open={Boolean(deleting)}
        onClose={() => setDeleting(null)}
        onConfirm={handleDelete}
        title="حذف البلاغ؟"
        message={
          deleting
            ? `سيُزال ${deleting.phone_model} (${deleting.imei}) من القاعدة المشتركة.`
            : ''
        }
        confirmLabel="حذف"
      />
    </div>
  )
}
