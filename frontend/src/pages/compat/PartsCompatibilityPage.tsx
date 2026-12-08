import { useEffect, useRef, useState } from 'react'
import { Puzzle } from 'lucide-react'
import { Button } from '../../components/ui/Button'
import { useCurrentStore } from '../../hooks/useCurrentStore'
import { useAuthStore } from '../../stores/authStore'

export function PartsCompatibilityPage() {
  const store = useCurrentStore()
  const refreshStores = useAuthStore((s) => s.refreshStores)
  const syncedRef = useRef(false)
  const [syncing, setSyncing] = useState(true)

  const featureEnabled = Boolean(store?.compat_enabled)

  useEffect(() => {
    if (syncedRef.current) return
    syncedRef.current = true
    refreshStores()
      .catch(() => {})
      .finally(() => setSyncing(false))
  }, [refreshStores])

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
        <Puzzle className="mx-auto mb-4 h-12 w-12 text-[var(--text-muted)]" />
        <h1 className="text-xl font-bold">التوافقات غير مفعّلة</h1>
        <p className="mt-2 text-sm text-[var(--text-muted)]">
          هذه الميزة تُفعَّل من إدارة المنصة (Super Admin) لكل متجر على حدة — مثل معرض المتجر.
        </p>
        {store && (
          <p className="mt-3 rounded-xl bg-[var(--bg-muted)] px-4 py-3 text-sm">
            المتجر الحالي: <strong>{store.name}</strong>
            <span className="mt-1 block text-xs text-[var(--text-muted)]">
              فعّل «Compat enabled» لهذا المتجر في Admin ثم اضغط «حفظ».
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
    <div className="mx-auto max-w-lg py-16 text-center">
      <Puzzle className="mx-auto mb-4 h-12 w-12 text-[var(--text-muted)]" />
      <div className="flex items-center justify-center gap-2">
        <h1 className="text-xl font-bold">توافق القطع</h1>
        <span className="rounded-full bg-amber-500/15 px-2.5 py-0.5 text-xs font-semibold text-amber-600 dark:text-amber-300">
          قريباً
        </span>
      </div>
      <p className="mt-3 text-sm text-[var(--text-muted)]">
        الميزة مفعّلة لهذا المتجر، والخدمة قيد التجهيز.
      </p>
    </div>
  )
}
