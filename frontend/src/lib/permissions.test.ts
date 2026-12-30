import assert from 'node:assert/strict'
import { test } from 'node:test'
import { canAccessRoute, hasPermission, homePathForStore } from './permissions.ts'
import type { Role } from '../types'

function role(permissions: string[]): Role {
  return { permissions } as unknown as Role
}

test('owner with full permissions lands on dashboard', () => {
  const store = { role: role(['*']) }
  assert.equal(homePathForStore(store), '/dashboard')
  assert.equal(hasPermission(store.role, 'team'), true)
  assert.equal(canAccessRoute(store.role, '/repairs'), true)
})

test('cashier without dashboard lands on pos', () => {
  const store = { role: role(['pos', 'sales']) }
  assert.equal(homePathForStore(store), '/pos')
  assert.equal(canAccessRoute(store.role, '/dashboard'), false)
  assert.equal(canAccessRoute(store.role, '/pos'), true)
  assert.equal(canAccessRoute(store.role, '/team'), false)
  assert.equal(canAccessRoute(store.role, '/telegram'), true)
  assert.equal(canAccessRoute(store.role, '/repairs'), false)
})

test('technician lands on repairs when dashboard is hidden', () => {
  const store = { role: role(['repairs', 'customers_read']) }
  assert.equal(homePathForStore(store), '/repairs')
  assert.equal(canAccessRoute(store.role, '/dashboard'), false)
  assert.equal(canAccessRoute(store.role, '/pos'), false)
})

test('user with no permissions goes to no-access', () => {
  assert.equal(homePathForStore({ role: role([]) }), '/no-access')
  assert.equal(homePathForStore({ role: null }), '/no-access')
})

test('disabled labels are skipped as a home page', () => {
  const store = { role: role(['labels', 'customers']), label_printing_enabled: false }
  assert.equal(homePathForStore(store), '/customers')
})

test('new modules use their own permissions', () => {
  const borrowed = role(['pos', 'sales', 'products', 'products_read', 'dashboard', 'settings', 'repairs'])
  assert.equal(canAccessRoute(borrowed, '/labels'), false)
  assert.equal(canAccessRoute(borrowed, '/products/barcode-print'), false)
  assert.equal(canAccessRoute(borrowed, '/blacklist'), false)
  assert.equal(canAccessRoute(borrowed, '/compat/parts'), false)
  assert.equal(canAccessRoute(borrowed, '/cashbox'), false)
  assert.equal(canAccessRoute(borrowed, '/catalog/settings'), false)
  assert.equal(canAccessRoute(borrowed, '/store-app'), false)

  assert.equal(canAccessRoute(role(['labels']), '/labels'), true)
  assert.equal(canAccessRoute(role(['labels']), '/products/barcode-print'), true)
  assert.equal(canAccessRoute(role(['blacklist']), '/blacklist'), true)
  assert.equal(canAccessRoute(role(['compat']), '/compat/parts'), true)
  assert.equal(canAccessRoute(role(['cashbox']), '/cashbox'), true)
  assert.equal(canAccessRoute(role(['catalog']), '/catalog/settings'), true)
  assert.equal(canAccessRoute(role(['store_app']), '/store-app'), true)
})

test('team page stays owner-only even if team is granted', () => {
  assert.equal(canAccessRoute(role(['team', 'dashboard']), '/team'), false)
  assert.equal(canAccessRoute(role(['*']), '/team'), true)
  assert.equal(homePathForStore({ role: role(['team', 'pos']) }), '/pos')
})

test('a cashier granted only blacklist lands on the blacklist', () => {
  const store = { role: role(['blacklist']), blacklist_enabled: true }
  assert.equal(homePathForStore(store), '/blacklist')
  assert.equal(homePathForStore({ role: role(['blacklist']), blacklist_enabled: false }), '/no-access')
})
