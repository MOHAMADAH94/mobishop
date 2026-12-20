import { cn } from '../../lib/utils'
import { normalizeDigits } from '../../lib/digits'
import type { ChangeEvent, InputHTMLAttributes } from 'react'

interface Props extends InputHTMLAttributes<HTMLInputElement> {
  label?: string
  error?: string
}

export function Input({ className, label, error, id, onChange, ...props }: Props) {
  const inputId = id || props.name
  const numeric = props.type === 'number'
  const handleChange = (event: ChangeEvent<HTMLInputElement>) => {
    if (!onChange) return
    if (!numeric) {
      onChange(event)
      return
    }
    const normalized = normalizeDigits(event.target.value)
    if (normalized !== event.target.value) event.target.value = normalized
    onChange(event)
  }
  return (
    <div className="space-y-1.5">
      {label && (
        <label htmlFor={inputId} className="block text-sm font-medium text-[var(--text)]">
          {label}
        </label>
      )}
      <input
        id={inputId}
        lang={props.type === 'date' || numeric ? 'en' : props.lang}
        className={cn(
          'w-full rounded-xl border border-[var(--border)] bg-[var(--bg-card)] px-4 py-2.5',
          'text-[var(--text)] placeholder:text-[var(--text-muted)]',
          'focus:outline-none focus:ring-2 focus:ring-[var(--primary)]/40 focus:border-[var(--primary)]',
          'transition-shadow',
          error && 'border-[var(--danger)]',
          className,
        )}
        {...props}
        type={numeric ? 'text' : props.type}
        inputMode={numeric ? (props.inputMode || 'decimal') : props.inputMode}
        dir={numeric ? 'ltr' : props.dir}
        onChange={handleChange}
      />
      {error && <p className="text-xs text-[var(--danger)]">{error}</p>}
    </div>
  )
}
