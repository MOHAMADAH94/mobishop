import { useEffect, useMemo } from 'react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import {
  LayoutDashboard,
  Package,
  ShoppingCart,
  Users,
  FileText,
  Settings,
  Tags,
  ClipboardList,
  UserCog,
  Wrench,
  Wallet,
  Truck,
  PackagePlus,
  Receipt,
  Sparkles,
  Store,
  Smartphone,
  ShieldAlert,
  Puzzle,
  Banknote,
  Tag,
  Send,
  ChevronDown,
  type LucideIcon,
} from 'lucide-react'
import { cn } from '../../lib/utils'
import { canAccessRoute, homePathForStore } from '../../lib/permissions'
import { useAuthStore } from '../../stores/authStore'
import { useCurrentStore } from '../../hooks/useCurrentStore'
import { usePersistedSectionState } from '../../hooks/usePersistedSectionState'
import { useToastStore } from '../../stores/toastStore'
import type { Role } from '../../types'
import { BrandLogo } from '../BrandLogo'

type NavItem = {
  to: string
  icon: LucideIcon
  label: string
  ownerOnly?: boolean
  badge?: string
}

type NavSection = {
  id: string
  title: string
  items: NavItem[]
}

const SIDEBAR_SECTIONS_KEY = 'mobishop-sidebar-sections'

const SIDEBAR_SECTION_DEFAULTS: Record<string, boolean> = {
  home: true,
  sales: true,
  inventory: false,
  labels: false,
  purchases: false,
  repairs: true,
  ops: false,
  catalog: false,
  blacklist: false,
  compat: false,
  admin: false,
}

const navSections: NavSection[] = [
  {
    id: 'home',
    title: 'الرئيسية',
    items: [
      { to: '/dashboard', icon: LayoutDashboard, label: 'لوحة التحكم' },
      { to: '/smart-business', icon: Sparkles, label: 'مركز الأعمال الذكي' },
    ],
  },
  {
    id: 'sales',
    title: 'المبيعات',
    items: [
      { to: '/pos', icon: ShoppingCart, label: 'نقطة البيع' },
      { to: '/sales', icon: FileText, label: 'الفواتير' },
      { to: '/customers', icon: Users, label: 'العملاء' },
    ],
  },
  {
    id: 'inventory',
    title: 'المخزون',
    items: [
      { to: '/products', icon: Package, label: 'المنتجات' },
      { to: '/categories', icon: Tags, label: 'التصنيفات' },
      { to: '/inventory', icon: ClipboardList, label: 'سجل المخزون' },
    ],
  },
  {
    id: 'labels',
    title: 'الملصقات',
    items: [{ to: '/labels', icon: Tag, label: 'طباعة الملصقات' }],
  },
  {
    id: 'purchases',
    title: 'المشتريات',
    items: [
      { to: '/purchase-intake', icon: PackagePlus, label: 'إدخال مشتريات' },
      { to: '/purchases', icon: Receipt, label: 'فواتير الشراء' },
      { to: '/suppliers', icon: Truck, label: 'الموردون' },
    ],
  },
  {
    id: 'repairs',
    title: 'الصيانة والإصلاح',
    items: [
      { to: '/repairs', icon: Wrench, label: 'الصيانة والإصلاح' },
    ],
  },
  {
    id: 'ops',
    title: 'العمليات',
    items: [
      { to: '/expenses', icon: Wallet, label: 'المصاريف' },
      { to: '/cashbox', icon: Banknote, label: 'صندوق العملات' },
    ],
  },
  {
    id: 'catalog',
    title: 'المعرض',
    items: [
      { to: '/catalog/settings', icon: Store, label: 'معرض المتجر' },
      { to: '/store-app', icon: Smartphone, label: 'تطبيق متجرك' },
    ],
  },
  {
    id: 'blacklist',
    title: 'القائمة السوداء',
    items: [{ to: '/blacklist', icon: ShieldAlert, label: 'القائمة السوداء' }],
  },
  {
    id: 'compat',
    title: 'التوافقات',
    items: [{ to: '/compat/parts', icon: Puzzle, label: 'توافق القطع', badge: 'قريباً' }],
  },
  {
    id: 'admin',
    title: 'الإدارة',
    items: [
      { to: '/team', icon: UserCog, label: 'الفريق', ownerOnly: true },
      { to: '/settings', icon: Settings, label: 'الإعدادات' },
      { to: '/telegram', icon: Send, label: 'تيليغرام' },
    ],
  },
]

function featureOpen(path: string, store: ReturnType<typeof useCurrentStore>) {
  if (path === '/labels') return store?.label_printing_enabled !== false
  if (path === '/catalog/settings') return Boolean(store?.catalog_enabled)
  if (path === '/store-app') return Boolean(store?.store_app_enabled)
  if (path === '/blacklist') return Boolean(store?.blacklist_enabled)
  if (path === '/compat/parts') return Boolean(store?.compat_enabled)
  if (path === '/telegram') return store?.telegram_enabled !== false
  return true
}

function isItemVisible(item: NavItem, roleCode?: string, role?: Role | null, store?: ReturnType<typeof useCurrentStore>) {
  if (!featureOpen(item.to, store ?? null)) return false
  if (item.ownerOnly) return roleCode === 'owner'
  return canAccessRoute(role, item.to)
}

function pathMatchesItem(pathname: string, to: string) {
  if (to === '/smart-business') return pathname === to || pathname.startsWith(`${to}/`)
  return pathname === to || pathname.startsWith(`${to}/`)
}

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  const store = useCurrentStore()
  const location = useLocation()
  const navigate = useNavigate()
  const { stores, currentStoreId, setCurrentStore } = useAuthStore()
  const toast = useToastStore((s) => s.add)
  const sectionDefaults = useMemo(() => SIDEBAR_SECTION_DEFAULTS, [])
  const { isOpen, toggle, setOpen } = usePersistedSectionState(SIDEBAR_SECTIONS_KEY, sectionDefaults)

  const handleStoreChange = (id: number) => {
    if (id === currentStoreId) return
    setCurrentStore(id)
    const nextStore = stores.find((s) => s.id === id)
    toast(nextStore ? `تم التبديل إلى ${nextStore.name}` : 'تم تبديل المتجر', 'success')
    if (nextStore && !canAccessRoute(nextStore.role, location.pathname)) {
      navigate(homePathForStore(nextStore), { replace: true })
    }
    onNavigate?.()
  }

  const sections = navSections
    .map((section) => ({
      ...section,
      items: section.items.filter((item) => isItemVisible(item, store?.role?.code, store?.role, store)),
    }))
    .filter((section) => section.items.length > 0)

  useEffect(() => {
    const active = sections.find((section) =>
      section.items.some((item) => pathMatchesItem(location.pathname, item.to)),
    )
    if (active) setOpen(active.id, true)
  }, [location.pathname]) // eslint-disable-line react-hooks/exhaustive-deps -- open active section on route change

  return (
    <aside className="flex h-full w-64 flex-col bg-[var(--sidebar)] text-[var(--sidebar-text)]">
      <div className="flex items-center gap-3 border-b border-white/10 px-5 py-5">
        <BrandLogo className="h-10 w-10 shrink-0 rounded-xl" />
        <div>
          <p className="font-bold text-white">موبي شوب</p>
          <p className="truncate text-xs opacity-70">{store?.name || '—'}</p>
        </div>
      </div>
      {stores.length > 1 && (
        <div className="border-b border-white/10 px-4 py-3">
          <label className="mb-1 block text-xs opacity-70">المتجر النشط</label>
          <select
            value={currentStoreId ?? ''}
            onChange={(e) => handleStoreChange(Number(e.target.value))}
            className="mobishop-select w-full appearance-none rounded-lg border border-white/20 bg-white/10 px-3 py-2 text-sm text-white"
          >
            {stores.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </div>
      )}
      <nav className="flex-1 overflow-y-auto p-3">
        {sections.map((section, index) => {
          const open = isOpen(section.id)
          return (
            <div key={section.id} className={cn(index > 0 && 'mt-3 border-t border-white/10 pt-3')}>
              <button
                type="button"
                onClick={() => toggle(section.id)}
                aria-expanded={open}
                className="mb-1 flex w-full items-center gap-2 rounded-lg px-3 py-1.5 text-[11px] font-semibold tracking-wide text-white/55 transition-colors hover:bg-white/5 hover:text-white/80"
              >
                <ChevronDown
                  className={cn(
                    'h-3.5 w-3.5 shrink-0 transition-transform',
                    open ? 'rotate-0' : '-rotate-90',
                  )}
                />
                <span className="min-w-0 flex-1 text-start">{section.title}</span>
                <span className="rounded-full bg-white/10 px-1.5 py-0.5 text-[10px] text-white/50">
                  {section.items.length}
                </span>
              </button>
              {open && (
                <div className="space-y-0.5">
                  {section.items.map(({ to, icon: Icon, label, badge }) => (
                    <NavLink
                      key={to}
                      to={to}
                      end={to !== '/smart-business'}
                      onClick={onNavigate}
                      className={({ isActive }) =>
                        cn(
                          'flex items-center gap-3 rounded-xl px-4 py-2.5 text-sm transition-colors',
                          isActive
                            ? 'bg-[var(--sidebar-active)] font-medium text-white'
                            : 'hover:bg-white/10 hover:text-white',
                        )
                      }
                    >
                      <Icon className="h-5 w-5 shrink-0" />
                      <span className="min-w-0 flex-1 truncate">{label}</span>
                      {badge && (
                        <span className="shrink-0 rounded-full bg-amber-400/20 px-2 py-0.5 text-[10px] font-semibold text-amber-200">
                          {badge}
                        </span>
                      )}
                    </NavLink>
                  ))}
                </div>
              )}
            </div>
          )
        })}
      </nav>
      {store?.subscription?.status === 'trial' && (
        <div className="m-3 rounded-xl bg-amber-500/20 p-3 text-xs text-amber-200">
          فترة تجريبية — جرّب كل الميزات
        </div>
      )}
    </aside>
  )
}
