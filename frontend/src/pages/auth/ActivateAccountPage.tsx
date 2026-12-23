import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api, getErrorMessage } from '../../api/client'
import { BrandLogo } from '../../components/BrandLogo'
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Input'
import { Card } from '../../components/ui/Card'
import { useAuthStore } from '../../stores/authStore'
import { extractList } from '../../lib/apiHelpers'
import { homePathForStore } from '../../lib/permissions'
import type { Store, User } from '../../types'

export function ActivateAccountPage() {
  const { token } = useParams()
  const navigate = useNavigate()
  const logout = useAuthStore((s) => s.logout)
  const setAuth = useAuthStore((s) => s.setAuth)
  const setStores = useAuthStore((s) => s.setStores)
  const setCurrentStore = useAuthStore((s) => s.setCurrentStore)
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [username, setUsername] = useState('')
  const [firstName, setFirstName] = useState('')
  const [password, setPassword] = useState('')
  const [passwordConfirm, setPasswordConfirm] = useState('')

  useEffect(() => {
    if (!token) {
      setError('رابط التفعيل غير صالح.')
      setLoading(false)
      return
    }
    api
      .get<{ username: string; first_name: string }>(`/auth/activate/${encodeURIComponent(token)}/`)
      .then(({ data }) => {
        setUsername(data.username)
        setFirstName(data.first_name || '')
      })
      .catch((err) => setError(getErrorMessage(err)))
      .finally(() => setLoading(false))
  }, [token])

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!token) return
    setError('')
    if (password.length < 8) {
      setError('كلمة المرور يجب أن تكون 8 أحرف على الأقل.')
      return
    }
    if (password !== passwordConfirm) {
      setError('كلمات المرور غير متطابقة.')
      return
    }
    setSaving(true)
    try {
      const { data: activated } = await api.post<{ username?: string }>(`/auth/activate/${encodeURIComponent(token)}/`, {
        password,
        password_confirm: passwordConfirm,
      })
      const employeeUsername = activated.username || username
      logout()
      delete api.defaults.headers.Authorization
      try {
        const { data: tokens } = await api.post('/auth/login/', {
          username: employeeUsername,
          password,
        })
        const { data: user } = await api.get<User>('/auth/me/', {
          headers: { Authorization: `Bearer ${tokens.access}` },
        })
        setAuth(user, tokens.access, tokens.refresh)
        const { data: storesData } = await api.get<Store[] | { results: Store[] }>('/stores/', {
          headers: { Authorization: `Bearer ${tokens.access}` },
        })
        const stores = extractList(storesData)
        setStores(stores)
        if (stores.length === 0) {
          navigate('/', { replace: true })
          return
        }
        const store = stores[0]
        setCurrentStore(store.id)
        navigate(homePathForStore(store), { replace: true })
      } catch {
        logout()
        delete api.defaults.headers.Authorization
        navigate(`/login?username=${encodeURIComponent(employeeUsername)}`, { replace: true })
      }
    } catch (err) {
      setError(getErrorMessage(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center p-6">
      <Card className="w-full max-w-md">
        <div className="mb-6 flex items-center gap-3">
          <BrandLogo className="h-10 w-10 rounded-xl" />
          <div>
            <h1 className="text-2xl font-bold">تفعيل الحساب</h1>
            <p className="text-sm text-[var(--text-muted)]">ضع كلمة مرورك لتبدأ العمل في المتجر.</p>
          </div>
        </div>

        {loading ? (
          <p className="text-sm text-[var(--text-muted)]">جاري التحقق من الرابط...</p>
        ) : error && !username ? (
          <div className="space-y-4">
            <p className="rounded-xl border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-700 dark:text-red-300">
              {error}
            </p>
            <Link to="/login" className="block text-center text-sm font-medium text-[var(--primary)] hover:underline">
              العودة لتسجيل الدخول
            </Link>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="space-y-4">
            {error && (
              <p className="rounded-xl border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-700 dark:text-red-300">
                {error}
              </p>
            )}
            <p className="text-sm text-[var(--text-muted)]">
              {firstName ? `مرحباً ${firstName}. ` : ''}
              اسم المستخدم: <span className="font-semibold text-[var(--text)]">{username}</span>
            </p>
            <Input
              label="كلمة المرور"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete="new-password"
            />
            <Input
              label="تأكيد كلمة المرور"
              type="password"
              value={passwordConfirm}
              onChange={(e) => setPasswordConfirm(e.target.value)}
              required
              autoComplete="new-password"
            />
            <Button type="submit" className="w-full" loading={saving}>
              تفعيل الحساب
            </Button>
          </form>
        )}
      </Card>
    </div>
  )
}
