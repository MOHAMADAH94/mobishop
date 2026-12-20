import { lazy, Suspense, useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { canAccessRoute } from '../../lib/permissions'
import { useCurrentStore } from '../../hooks/useCurrentStore'
import { Sidebar } from './Sidebar'
import { Header } from './Header'
import { StoreBanner } from './StoreBanner'
import { OfflineBanner } from './OfflineBanner'
import { useAuthStore } from '../../stores/authStore'
import { cn } from '../../lib/utils'

const AssistantFab = lazy(() =>
  import('../assistant/AssistantFab').then((m) => ({ default: m.AssistantFab })),
)

function routeFeatureOpen(path: string, store: ReturnType<typeof useCurrentStore>) {
  if (path === '/labels' || path.startsWith('/labels/')) return store?.label_printing_enabled !== false
  if (path.startsWith('/catalog/')) return Boolean(store?.catalog_enabled)
  if (path === '/store-app') return Boolean(store?.store_app_enabled)
  if (path === '/blacklist') return Boolean(store?.blacklist_enabled)
  if (path.startsWith('/compat/')) return Boolean(store?.compat_enabled)
  return true
}

export function AppLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const storeVersion = useAuthStore((s) => s.storeVersion ?? 0)
  const store = useCurrentStore()
  const location = useLocation()
  const roleCode = store?.role?.code
  const ownerOnly = location.pathname === '/catalog/settings' || location.pathname === '/store-app'
  const permitted = canAccessRoute(store?.role, location.pathname)
    && routeFeatureOpen(location.pathname, store)
    && (!ownerOnly || roleCode === 'owner')

  useEffect(() => {
    if (!sidebarOpen) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prev
    }
  }, [sidebarOpen])

  if (!permitted) return <Navigate to="/dashboard" replace />

  const mobileSidebar =
    sidebarOpen &&
    createPortal(
      <>
        <div
          className="fixed inset-0 z-40 bg-black/50 lg:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden
        />
        <div className="fixed inset-y-0 right-0 z-50 w-64 max-w-[85vw] lg:hidden">
          <Sidebar onNavigate={() => setSidebarOpen(false)} />
        </div>
      </>,
      document.body,
    )

  return (
    <div className="flex min-h-screen min-w-0 overflow-x-hidden">
      <div className="hidden shrink-0 lg:block">
        <Sidebar />
      </div>
      {mobileSidebar}
      <div className="flex min-w-0 flex-1 flex-col">
        <Header onMenuClick={() => setSidebarOpen(true)} />
        <main className={cn('min-w-0 flex-1 p-4 lg:p-6')}>
          <StoreBanner />
          <OfflineBanner />
          <Outlet key={storeVersion} />
        </main>
      </div>
      <Suspense fallback={null}>
        <AssistantFab />
      </Suspense>
    </div>
  )
}
