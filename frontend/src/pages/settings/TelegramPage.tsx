import { TelegramIntegrationPanel } from '../../components/settings/TelegramIntegrationPanel'
import { useCurrentStore } from '../../hooks/useCurrentStore'

export function TelegramPage() {
  const store = useCurrentStore()
  const enabled = store?.telegram_enabled !== false

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <h1 className="text-2xl font-bold">تيليغرام</h1>
      {enabled ? (
        <TelegramIntegrationPanel />
      ) : (
        <p className="text-sm text-[var(--text-muted)]">تكامل تيليغرام غير مفعّل لهذا المتجر.</p>
      )}
    </div>
  )
}
