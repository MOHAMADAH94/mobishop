import { useEffect, useState } from 'react'
import { Copy, Pause, Play, Trash2, UserCog, UserPlus } from 'lucide-react'
import { api, getErrorMessage } from '../../api/client'
import { Button } from '../../components/ui/Button'
import { Input } from '../../components/ui/Input'
import { Card } from '../../components/ui/Card'
import { Modal } from '../../components/ui/Modal'
import { Badge } from '../../components/ui/Badge'
import { ConfirmModal } from '../../components/ui/ConfirmModal'
import { RolePermissionsPanel } from '../../components/team/RolePermissionsPanel'
import { useToastStore } from '../../stores/toastStore'
import { useAuthStore } from '../../stores/authStore'
import { extractList } from '../../lib/apiHelpers'
import { PERMISSION_LABELS } from '../../lib/permissions'
import type { Role } from '../../types'

const roleLabels: Record<string, string> = {
  owner: 'مالك',
  manager: 'مدير',
  cashier: 'كاشير',
  technician: 'فني صيانة',
}

function roleDisplayName(role: Role): string {
  const name = role.name?.trim()
  if (name && !name.includes('?')) return name
  return roleLabels[role.code] || role.code
}

interface Member {
  id: number
  user: { id: number; username: string; full_name: string; email: string; needs_activation?: boolean }
  role: Role
  is_active: boolean
}

interface InviteResponse extends Member {
  activation_token?: string
  activation_expires_at?: string
}

interface RolePermissionRow {
  role: Role
  permissions: string[]
}

interface PermissionsResponse {
  available_permissions: { code: string; label: string }[]
  roles: RolePermissionRow[]
}

function activationUrl(token: string) {
  return `${window.location.origin}/activate/${token}`
}

export function TeamPage() {
  const toast = useToastStore((s) => s.add)
  const refreshStores = useAuthStore((s) => s.refreshStores)
  const isOwner = useAuthStore((s) => s.currentStore()?.role?.code === 'owner')
  const [members, setMembers] = useState<Member[]>([])
  const [roles, setRoles] = useState<Role[]>([])
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({ username: '', email: '', role_id: '', first_name: '', last_name: '' })
  const [loading, setLoading] = useState(false)
  const [permData, setPermData] = useState<PermissionsResponse | null>(null)
  const [permDraft, setPermDraft] = useState<Record<string, string[]>>({})
  const [permSaving, setPermSaving] = useState<string | null>(null)
  const [expandedRole, setExpandedRole] = useState<string | null>(null)
  const [linkInfo, setLinkInfo] = useState<{ username: string; url: string } | null>(null)
  const [reissuing, setReissuing] = useState<number | null>(null)
  const [pendingAction, setPendingAction] = useState<{ member: Member; kind: 'suspend' | 'resume' | 'delete' } | null>(null)
  const [actionBusy, setActionBusy] = useState(false)

  const load = () => {
    api
      .get<Member[] | { results: Member[] }>('/stores/members/')
      .then(({ data }) => setMembers(extractList(data)))
      .catch((err) => toast(getErrorMessage(err), 'error'))
  }

  const loadPermissions = () => {
    if (!isOwner) return
    api
      .get<PermissionsResponse>('/stores/role-permissions/')
      .then(({ data }) => {
        setPermData(data)
        const draft: Record<string, string[]> = {}
        data.roles.forEach((r) => {
          draft[r.role.code] = [...r.permissions]
        })
        setPermDraft(draft)
      })
      .catch((err) => toast(getErrorMessage(err), 'error'))
  }

  useEffect(() => {
    load()
    api
      .get<Role[] | { results: Role[] }>('/stores/roles/')
      .then(({ data }) => {
        const list = extractList(data)
        setRoles(list)
        const defaultRole = list.find((r) => r.code === 'cashier') || list.find((r) => r.code === 'manager') || list[0]
        if (defaultRole) setForm((f) => ({ ...f, role_id: String(defaultRole.id) }))
      })
      .catch((err) => toast(getErrorMessage(err), 'error'))
    loadPermissions()
  }, [isOwner])

  const copyLink = async (url: string) => {
    try {
      await navigator.clipboard.writeText(url)
      toast('تم نسخ رابط التفعيل', 'success')
    } catch {
      toast('انسخ الرابط يدوياً', 'error')
    }
  }

  const invite = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!form.username.trim() && !form.email.trim()) {
      toast('أدخل اسم المستخدم أو البريد', 'error')
      return
    }
    setLoading(true)
    try {
      const { data } = await api.post<InviteResponse>('/stores/invite/', {
        username: form.username.trim(),
        email: form.email.trim(),
        first_name: form.first_name,
        last_name: form.last_name,
        role_id: parseInt(form.role_id, 10),
      })
      setOpen(false)
      setForm((f) => ({ ...f, username: '', email: '', first_name: '', last_name: '' }))
      load()
      if (data.activation_token) {
        const url = activationUrl(data.activation_token)
        setLinkInfo({ username: data.user.username, url })
        toast('أرسل رابط التفعيل للموظف', 'success')
      } else {
        toast('تمت إضافة الموظف. حسابه مفعّل مسبقاً.', 'success')
      }
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setLoading(false)
    }
  }

  const reissue = async (member: Member) => {
    setReissuing(member.id)
    try {
      const { data } = await api.post<InviteResponse>(`/stores/members/${member.id}/activation-link/`)
      if (data.activation_token) {
        setLinkInfo({ username: data.user.username, url: activationUrl(data.activation_token) })
      }
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setReissuing(null)
    }
  }

  const runMemberAction = async () => {
    if (!pendingAction) return
    const { member, kind } = pendingAction
    setActionBusy(true)
    try {
      if (kind === 'delete') {
        await api.delete(`/stores/members/${member.id}/`)
        toast('تم حذف الموظف من المتجر', 'success')
      } else if (kind === 'suspend') {
        await api.post(`/stores/members/${member.id}/suspend/`)
        toast('تم تعطيل الموظف مؤقتاً', 'success')
      } else {
        await api.post(`/stores/members/${member.id}/resume/`)
        toast('تم إعادة تفعيل الموظف', 'success')
      }
      setPendingAction(null)
      load()
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setActionBusy(false)
    }
  }

  const togglePermission = (roleCode: string, permCode: string) => {
    setPermDraft((prev) => {
      const current = prev[roleCode] || []
      const next = current.includes(permCode)
        ? current.filter((p) => p !== permCode)
        : [...current, permCode]
      return { ...prev, [roleCode]: next }
    })
  }

  const saveRolePermissions = async (roleCode: string) => {
    setPermSaving(roleCode)
    try {
      await api.put('/stores/role-permissions/', {
        role_code: roleCode,
        permissions: permDraft[roleCode] || [],
      })
      toast(`تم حفظ صلاحيات ${roleLabels[roleCode] || roleCode}`, 'success')
      loadPermissions()
      await refreshStores()
    } catch (err) {
      toast(getErrorMessage(err), 'error')
    } finally {
      setPermSaving(null)
    }
  }

  const availablePerms = (permData?.available_permissions ?? Object.entries(PERMISSION_LABELS).map(([code, label]) => ({ code, label })))
    .filter((perm) => perm.code !== 'team')

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">فريق العمل</h1>
        {isOwner && (
          <Button onClick={() => setOpen(true)}>
            <UserPlus className="h-4 w-4" />
            إضافة موظف
          </Button>
        )}
      </div>

      {isOwner && permData && (
        <RolePermissionsPanel
          roles={permData.roles}
          availablePerms={availablePerms}
          permDraft={permDraft}
          expandedRole={expandedRole}
          permSaving={permSaving}
          onToggleExpand={(code) => setExpandedRole((prev) => (prev === code ? null : code))}
          onTogglePermission={togglePermission}
          onSave={saveRolePermissions}
        />
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        {members.map((m) => {
          const manageable = isOwner && m.role.code !== 'owner'
          return (
          <Card key={m.id} className={`flex items-start gap-4 ${m.is_active ? '' : 'opacity-70'}`}>
            <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full bg-[var(--primary)]/20">
              <UserCog className="h-6 w-6 text-[var(--primary)]" />
            </div>
            <div className="min-w-0 flex-1">
              <p className="font-semibold">{m.user.full_name || m.user.username}</p>
              <p className="text-sm text-[var(--text-muted)]">{m.user.username}</p>
              {m.user.email && <p className="truncate text-sm text-[var(--text-muted)]">{m.user.email}</p>}
              {!m.is_active && (
                <p className="mt-1 text-xs font-medium text-amber-600">معطّل مؤقتاً</p>
              )}
              {m.user.needs_activation && (
                <p className="mt-1 text-xs text-amber-600">بانتظار التفعيل</p>
              )}
              {manageable && (
                <div className="mt-3 flex flex-wrap gap-2">
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={() => setPendingAction({ member: m, kind: m.is_active ? 'suspend' : 'resume' })}
                  >
                    {m.is_active ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
                    {m.is_active ? 'تعطيل مؤقت' : 'إعادة التفعيل'}
                  </Button>
                  <Button
                    type="button"
                    variant="danger"
                    size="sm"
                    onClick={() => setPendingAction({ member: m, kind: 'delete' })}
                  >
                    <Trash2 className="h-4 w-4" />
                    حذف الموظف
                  </Button>
                </div>
              )}
            </div>
            <div className="flex flex-col items-end gap-2">
              <Badge variant="primary">{roleDisplayName(m.role)}</Badge>
              {isOwner && m.is_active && m.user.needs_activation && (
                <Button
                  type="button"
                  variant="secondary"
                  loading={reissuing === m.id}
                  onClick={() => reissue(m)}
                >
                  رابط تفعيل جديد
                </Button>
              )}
            </div>
          </Card>
          )
        })}
      </div>

      <ConfirmModal
        open={Boolean(pendingAction)}
        onClose={() => { if (!actionBusy) setPendingAction(null) }}
        onConfirm={runMemberAction}
        loading={actionBusy}
        title={
          pendingAction?.kind === 'delete'
            ? 'حذف الموظف'
            : pendingAction?.kind === 'suspend'
              ? 'تعطيل مؤقت'
              : 'إعادة التفعيل'
        }
        confirmLabel={
          pendingAction?.kind === 'delete'
            ? 'حذف'
            : pendingAction?.kind === 'suspend'
              ? 'تعطيل مؤقت'
              : 'إعادة التفعيل'
        }
        message={
          pendingAction
            ? pendingAction.kind === 'delete'
              ? `سيتم حذف ${pendingAction.member.user.full_name || pendingAction.member.user.username} من هذا المتجر. سجل المبيعات السابق يبقى محفوظاً.`
              : pendingAction.kind === 'suspend'
                ? `سيتم تعطيل ${pendingAction.member.user.full_name || pendingAction.member.user.username} مؤقتاً، ولن يستطيع الدخول إلى المتجر حتى تعيد تفعيله.`
                : `سيتم إعادة تفعيل ${pendingAction.member.user.full_name || pendingAction.member.user.username} وعودة صلاحياته.`
            : ''
        }
      />

      <Modal open={open} onClose={() => setOpen(false)} title="إضافة موظف">
        <form onSubmit={invite} className="space-y-4">
          <Input
            label="اسم المستخدم"
            value={form.username}
            onChange={(e) => setForm({ ...form, username: e.target.value })}
            autoComplete="off"
          />
          <Input
            label="البريد (اختياري)"
            type="email"
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
          />
          <Input label="الاسم الأول" value={form.first_name} onChange={(e) => setForm({ ...form, first_name: e.target.value })} />
          <Input label="اسم العائلة" value={form.last_name} onChange={(e) => setForm({ ...form, last_name: e.target.value })} />
          <div>
            <label className="text-sm font-medium">الدور</label>
            <select
              value={form.role_id}
              onChange={(e) => setForm({ ...form, role_id: e.target.value })}
              className="mt-1 w-full rounded-xl border border-[var(--border)] bg-[var(--bg-card)] px-4 py-2.5 text-[var(--text)]"
            >
              {roles.filter((r) => r.code !== 'owner').map((r) => (
                <option key={r.id} value={r.id}>{roleDisplayName(r)}</option>
              ))}
            </select>
          </div>
          <p className="text-sm text-[var(--text-muted)]">
            بعد الإضافة يظهر رابط تفعيل. الموظف يفتحه ويضع كلمة مروره بنفسه.
          </p>
          <Button type="submit" loading={loading} className="w-full">إنشاء رابط التفعيل</Button>
        </form>
      </Modal>

      <Modal open={Boolean(linkInfo)} onClose={() => setLinkInfo(null)} title="رابط تفعيل الموظف">
        {linkInfo && (
          <div className="space-y-4">
            <p className="text-sm text-[var(--text-muted)]">
              أرسل هذا الرابط إلى <span className="font-semibold text-[var(--text)]">{linkInfo.username}</span>.
              صالح لمدة يومين، ويُستخدم مرة واحدة.
            </p>
            <p className="break-all rounded-xl border border-[var(--border)] bg-[var(--bg-muted)] px-3 py-2 text-sm">
              {linkInfo.url}
            </p>
            <Button type="button" className="w-full" onClick={() => copyLink(linkInfo.url)}>
              <Copy className="h-4 w-4" />
              نسخ الرابط
            </Button>
          </div>
        )}
      </Modal>
    </div>
  )
}
