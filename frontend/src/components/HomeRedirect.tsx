import { useEffect, useState } from 'react'
import { Navigate } from 'react-router-dom'
import { api } from '../api/client'
import { extractList } from '../lib/apiHelpers'
import { homePathForStore } from '../lib/permissions'
import { AccountBlockedPage, blockedAccountAccess } from '../pages/AccountBlockedPage'
import { useAuthStore } from '../stores/authStore'
import type { Store } from '../types'

export function HomeRedirect() {
  const accessToken = useAuthStore((s) => s.accessToken)
  const stores = useAuthStore((s) => s.stores)
  const currentStoreId = useAuthStore((s) => s.currentStoreId)
  const setStores = useAuthStore((s) => s.setStores)
  const [checked, setChecked] = useState(stores.length > 0)
  const [blocked, setBlocked] = useState<'' | 'suspended' | 'removed'>('')

  useEffect(() => {
    if (!accessToken) return
    if (stores.length > 0) {
      setChecked(true)
      return
    }
    let cancelled = false
    api
      .get<Store[] | { results: Store[] }>('/stores/')
      .then(async ({ data }) => {
        if (cancelled) return
        const list = extractList(data)
        setStores(list)
        if (list.length === 0) {
          const access = await blockedAccountAccess()
          if (!cancelled) setBlocked(access)
        }
      })
      .catch(() => {})
      .finally(() => {
        if (!cancelled) setChecked(true)
      })
    return () => {
      cancelled = true
    }
  }, [accessToken, stores.length, setStores])

  if (!accessToken) return <Navigate to="/login" replace />
  if (stores.length === 0 && !checked) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <div className="h-10 w-10 animate-spin rounded-full border-4 border-[var(--primary)]/30 border-t-[var(--primary)]" />
      </div>
    )
  }
  if (stores.length === 0 && blocked) return <AccountBlockedPage kind={blocked} />
  if (stores.length === 0) return <Navigate to="/create-store" replace />

  const store = stores.find((s) => s.id === currentStoreId) ?? stores[0]
  return <Navigate to={homePathForStore(store)} replace />
}
