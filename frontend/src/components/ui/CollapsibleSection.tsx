import { ChevronDown } from 'lucide-react'
import { cn } from '../../lib/utils'

export function CollapsibleSection({
  title,
  open,
  onToggle,
  children,
  badge,
  className,
}: {
  title: string
  open: boolean
  onToggle: () => void
  children: React.ReactNode
  badge?: React.ReactNode
  className?: string
}) {
  return (
    <section className={cn('rounded-2xl border border-[var(--border)] bg-[var(--bg-card)]', className)}>
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="flex w-full items-center gap-3 px-4 py-3 text-start transition-colors hover:bg-[var(--bg-muted)]/60"
      >
        <ChevronDown
          className={cn(
            'h-5 w-5 shrink-0 text-[var(--text-muted)] transition-transform',
            open ? 'rotate-0' : '-rotate-90',
          )}
        />
        <span className="min-w-0 flex-1 text-base font-semibold text-[var(--text)]">{title}</span>
        {badge}
      </button>
      {open && <div className="border-t border-[var(--border)] px-4 py-4">{children}</div>}
    </section>
  )
}
