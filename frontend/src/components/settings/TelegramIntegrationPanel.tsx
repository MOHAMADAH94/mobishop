import { useCallback, useEffect, useState } from 'react'
import { Send } from 'lucide-react'
import { api, getErrorMessage } from '../../api/client'
import { Button } from '../ui/Button'
import { Card, CardHeader, CardTitle } from '../ui/Card'
import { useToastStore } from '../../stores/toastStore'
import { useCurrentStore, useStoreVersion } from '../../hooks/useCurrentStore'

type Preference = { kind: string; label: string; enabled: boolean }

type TelegramStatus = {
  configured: boolean
  bot_username: string
  state: 'connected' | 'pending' | 'disconnected'
  store_name: string
  telegram_username: string
  preferences: Preference[]
}

export function TelegramIntegrationPanel() {
  const toast = useToastStore((s) => s.add)
  const store = useCurrentStore()
  const storeVersion = useStoreVersion()
  const [status, setStatus] = useState<TelegramStatus | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [deepLink, setDeepLink] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const { data } = await api.get<TelegramStatus>('/telegram/status/')
      setStatus(data)
      if (data.state !== 'pending') setDeepLink('')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load, store?.id, storeVersion])

  const connect = async () => {
    setBusy(true)
    setError('')
    try {
      const { data } = await api.post<{ deep_link: string }>('/telegram/link/')
      setDeepLink(data.deep_link)
      window.open(data.deep_link, '_blank', 'noopener,noreferrer')
      await load()
      toast('افتح تيليغرام وأكمل الربط خلال 5 دقائق', 'success')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const cancelPending = async () => {
    setBusy(true)
    try {
      const { data } = await api.delete<TelegramStatus>('/telegram/link/')
      setStatus(data)
      setDeepLink('')
      toast('تم إلغاء طلب الربط', 'success')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const disconnect = async () => {
    setBusy(true)
    try {
      const { data } = await api.post<TelegramStatus>('/telegram/disconnect/')
      setStatus(data)
      setDeepLink('')
      toast('تم قطع ربط تيليغرام', 'success')
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const sendTest = async () => {
    setBusy(true)
    try {
      await api.post('/telegram/test/')
      toast('تم إرسال رسالة تجريبية', 'success')
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setBusy(false)
    }
  }

  const togglePreference = async (kind: string, enabled: boolean) => {
    if (!status) return
    const next = status.preferences.map((item) => (
      item.kind === kind ? { ...item, enabled } : item
    ))
    setStatus({ ...status, preferences: next })
    try {
      const { data } = await api.put<{ preferences: Preference[] }>('/telegram/preferences/', {
        preferences: next.map((item) => ({ kind: item.kind, enabled: item.enabled })),
      })
      setStatus({ ...status, preferences: data.preferences })
    } catch (err) {
      toast(getErrorMessage(err), 'error')
      await load()
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Send className="h-5 w-5" />
          تيليغرام
        </CardTitle>
      </CardHeader>

      {loading && <p className="text-sm text-[var(--text-muted)]">جاري تحميل حالة تيليغرام...</p>}
      {!loading && error && <p className="mb-3 text-sm text-[var(--danger)]">{error}</p>}

      {!loading && status && !status.configured && (
        <p className="text-sm text-[var(--text-muted)]">
          ربط تيليغرام غير مفعّل على الخادم حالياً. باقي إعدادات المتجر تعمل كالمعتاد.
        </p>
      )}

      {!loading && status?.configured && status.state === 'disconnected' && (
        <div className="space-y-3">
          <p className="text-sm text-[var(--text-muted)]">
            اربط حساب تيليغرام الخاص بك بهذا المتجر لاستلام الإشعارات. الربط اختياري ولا يؤثر على عمل موبي شوب.
          </p>
          <Button type="button" loading={busy} onClick={connect}>ربط تيليغرام</Button>
        </div>
      )}

      {!loading && status?.configured && status.state === 'pending' && (
        <div className="space-y-3">
          <p className="text-sm">بانتظار تأكيد الربط من تيليغرام. الرمز صالح لمدة 5 دقائق.</p>
          {deepLink && (
            <a className="block break-all text-sm text-[var(--primary)]" href={deepLink} target="_blank" rel="noreferrer">
              فتح بوت موبي شوب
            </a>
          )}
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="secondary" loading={busy} onClick={load}>تحديث الحالة</Button>
            <Button type="button" variant="secondary" loading={busy} onClick={connect}>إنشاء رمز جديد</Button>
            <Button type="button" variant="ghost" loading={busy} onClick={cancelPending}>إلغاء</Button>
          </div>
        </div>
      )}

      {!loading && status?.configured && status.state === 'connected' && (
        <div className="space-y-4">
          <div className="text-sm">
            <p>الحالة: مرتبط</p>
            <p>المتجر: {status.store_name}</p>
            {status.telegram_username && <p>حساب تيليغرام: @{status.telegram_username}</p>}
          </div>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="secondary" loading={busy} onClick={sendTest}>إرسال رسالة تجريبية</Button>
            <Button type="button" variant="danger" loading={busy} onClick={disconnect}>قطع الربط</Button>
          </div>
          <div className="space-y-2">
            <p className="text-sm font-medium">الإشعارات</p>
            {status.preferences.length === 0 && (
              <p className="text-sm text-[var(--text-muted)]">لا توجد أنواع إشعارات متاحة لصلاحياتك.</p>
            )}
            {status.preferences.map((item) => (
              <label key={item.kind} className="flex items-center justify-between gap-3 rounded-xl border border-[var(--border)] px-3 py-2 text-sm">
                <span>{item.label}</span>
                <input
                  type="checkbox"
                  checked={item.enabled}
                  onChange={(e) => togglePreference(item.kind, e.target.checked)}
                />
              </label>
            ))}
          </div>
        </div>
      )}
    </Card>
  )
}
