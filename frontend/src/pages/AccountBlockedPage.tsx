import { useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import { Button } from '../components/ui/Button'
import { useAuthStore } from '../stores/authStore'
import type { User } from '../types'

export async function blockedAccountAccess(): Promise<'' | 'suspended' | 'removed'> {
  try {
    const { data } = await api.get<User>('/auth/me/')
    if (data.account_access === 'suspended' || data.account_access === 'removed') {
      return data.account_access
    }
    return ''
  } catch {
    return ''
  }
}

export function AccountBlockedPage({ kind }: { kind: 'suspended' | 'removed' }) {
  const navigate = useNavigate()
  const logout = useAuthStore((s) => s.logout)
  const suspended = kind === 'suspended'

  const leave = () => {
    logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="flex min-h-screen items-center justify-center p-6">
      <div className="w-full max-w-lg rounded-2xl border border-[var(--border)] bg-[var(--bg-card)] p-6 text-center">
        <h1 className="text-xl font-bold">{suspended ? 'الحساب معطّل مؤقتاً' : 'تم حذف الموظف من المتجر'}</h1>
        <p className="mt-2 text-sm text-[var(--text-muted)]">
          {suspended
            ? 'قام مالك المتجر بتعطيل هذا الحساب مؤقتاً. لا يمكنك الدخول إلى المتجر حتى يعيد تفعيله.'
            : 'قام مالك المتجر بحذف هذا الحساب من المتجر. تواصل مع مالك المتجر إذا كان هذا غير متوقع.'}
        </p>
        <Button className="mt-5" onClick={leave}>العودة لتسجيل الدخول</Button>
      </div>
    </div>
  )
}
