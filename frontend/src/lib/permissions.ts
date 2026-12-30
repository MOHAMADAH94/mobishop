import type { Role } from '../types'

export const PERMISSION_LABELS: Record<string, string> = {
  dashboard: 'لوحة التحكم',
  pos: 'نقطة البيع',
  sales: 'عرض الفواتير',
  sales_cancel: 'إلغاء الفواتير',
  sales_return: 'مرتجع جزئي',
  products: 'إدارة المنتجات',
  products_read: 'عرض المنتجات',
  categories: 'التصنيفات',
  inventory: 'سجل المخزون',
  customers: 'إدارة العملاء',
  customers_read: 'عرض العملاء',
  suppliers: 'إدارة الموردين',
  suppliers_read: 'عرض الموردين',
  purchases: 'إدخال مشتريات',
  purchases_read: 'عرض فواتير الشراء',
  purchases_cancel: 'إلغاء فواتير الشراء',
  expenses: 'إدارة المصاريف',
  expenses_read: 'عرض المصاريف',
  repairs: 'الصيانة',
  labels: 'طباعة الملصقات',
  cashbox: 'صندوق العملات',
  blacklist: 'القائمة السوداء',
  compat: 'توافق القطع',
  catalog: 'معرض المتجر',
  store_app: 'تطبيق المتجر',
  settings: 'الإعدادات',
  team: 'فريق العمل',
  decision_center: 'مركز القرارات',
  profit_intelligence: 'تحليل الأرباح',
  ai_assistant: 'المساعد الذكي',
}

export const ROUTE_PERMISSIONS: Record<string, string[]> = {
  '/dashboard': ['dashboard'],
  '/pos': ['pos'],
  '/products': ['products', 'products_read'],
  '/products/new': ['products'],
  '/categories': ['categories'],
  '/inventory': ['inventory'],
  '/labels': ['labels'],
  '/products/barcode-print': ['labels'],
  '/catalog/settings': ['catalog'],
  '/store-app': ['store_app'],
  '/blacklist': ['blacklist'],
  '/compat/parts': ['compat'],
  '/sales': ['sales', 'pos'],
  '/repairs': ['repairs'],
  '/expenses': ['expenses', 'expenses_read'],
  '/cashbox': ['cashbox'],
  '/customers': ['customers', 'customers_read'],
  '/suppliers': ['suppliers', 'suppliers_read'],
  '/purchase-intake': ['purchases'],
  '/purchases': ['purchases', 'purchases_read'],
  '/team': ['team'],
  '/settings': ['settings'],
  '/smart-business': ['decision_center', 'profit_intelligence', 'ai_assistant'],
  '/smart-business/decision-center': ['decision_center'],
  '/smart-business/profit-intelligence': ['profit_intelligence'],
  '/smart-business/assistant': ['ai_assistant'],
}

export function hasPermission(role: Role | null | undefined, ...perms: string[]): boolean {
  const list = role?.permissions ?? []
  if (list.includes('*')) return true
  return perms.some((p) => list.includes(p))
}

export function canAccessRoute(role: Role | null | undefined, path: string): boolean {
  const list = role?.permissions ?? []
  const allowed = (required: string[]) => list.includes('*') || required.some((p) => list.includes(p))

  if (path === '/no-access') return true
  if (path === '/telegram') return Boolean(role)
  if (path === '/team' || path.startsWith('/team/')) return list.includes('*')
  if (/^\/products\/\d+\/edit$/.test(path)) return allowed(['products'])

  const required = ROUTE_PERMISSIONS[path]
  if (required) return allowed(required)

  const prefixes = Object.keys(ROUTE_PERMISSIONS).sort((a, b) => b.length - a.length)
  for (const prefix of prefixes) {
    if (path.startsWith(`${prefix}/`)) return allowed(ROUTE_PERMISSIONS[prefix])
  }
  if (path.startsWith('/smart-business')) {
    return canAccessRoute(role, '/smart-business')
  }
  return false
}

const HOME_ROUTES = [
  '/dashboard',
  '/pos',
  '/sales',
  '/repairs',
  '/products',
  '/customers',
  '/cashbox',
  '/inventory',
  '/labels',
  '/blacklist',
  '/compat/parts',
  '/categories',
  '/purchase-intake',
  '/purchases',
  '/suppliers',
  '/expenses',
  '/catalog/settings',
  '/store-app',
  '/team',
  '/settings',
  '/smart-business/decision-center',
  '/smart-business/profit-intelligence',
  '/smart-business/assistant',
]

type HomeStore = {
  role?: Role | null
  label_printing_enabled?: boolean
  catalog_enabled?: boolean
  store_app_enabled?: boolean
  blacklist_enabled?: boolean
  compat_enabled?: boolean
} | null | undefined

function homeFeatureOpen(path: string, store: HomeStore) {
  if (path === '/labels') return store?.label_printing_enabled !== false
  if (path === '/blacklist') return Boolean(store?.blacklist_enabled)
  if (path === '/compat/parts') return Boolean(store?.compat_enabled)
  if (path === '/catalog/settings') return Boolean(store?.catalog_enabled)
  if (path === '/store-app') return Boolean(store?.store_app_enabled)
  return true
}

/** أول صفحة مسموحة لهذا الدور. لا تُرجع /dashboard إذا كانت اللوحة ممنوعة. */
export function homePathForStore(store: HomeStore): string {
  const role = store?.role
  for (const path of HOME_ROUTES) {
    if (canAccessRoute(role, path) && homeFeatureOpen(path, store)) return path
  }
  return '/no-access'
}
