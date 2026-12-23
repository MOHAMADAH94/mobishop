import { Navigate, Outlet } from 'react-router-dom'
import { HomeRedirect } from './HomeRedirect'
import { useAuthStore } from '../stores/authStore'

export function ProtectedRoute() {
  const accessToken = useAuthStore((s) => s.accessToken)
  if (!accessToken) return <Navigate to="/login" replace />
  return <Outlet />
}

export function GuestRoute() {
  const accessToken = useAuthStore((s) => s.accessToken)
  if (accessToken) return <HomeRedirect />
  return <Outlet />
}
