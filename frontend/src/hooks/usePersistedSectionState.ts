import { useCallback, useState } from 'react'

function readStored(key: string): Record<string, boolean> | null {
  try {
    const raw = localStorage.getItem(key)
    if (!raw) return null
    const parsed = JSON.parse(raw) as unknown
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return null
    return parsed as Record<string, boolean>
  } catch {
    return null
  }
}

/** Persist open/closed section map in localStorage; defaults apply only for missing keys. */
export function usePersistedSectionState(
  storageKey: string,
  defaults: Record<string, boolean>,
) {
  const [openMap, setOpenMap] = useState<Record<string, boolean>>(() => {
    const stored = readStored(storageKey)
    return { ...defaults, ...(stored || {}) }
  })

  const isOpen = useCallback((id: string) => openMap[id] ?? defaults[id] ?? false, [openMap, defaults])

  const toggle = useCallback(
    (id: string) => {
      setOpenMap((prev) => {
        const next = {
          ...prev,
          [id]: !(prev[id] ?? defaults[id] ?? false),
        }
        try {
          localStorage.setItem(storageKey, JSON.stringify(next))
        } catch {
          /* ignore quota / private mode */
        }
        return next
      })
    },
    [storageKey, defaults],
  )

  const setOpen = useCallback(
    (id: string, value: boolean) => {
      setOpenMap((prev) => {
        if ((prev[id] ?? defaults[id] ?? false) === value) return prev
        const next = { ...prev, [id]: value }
        try {
          localStorage.setItem(storageKey, JSON.stringify(next))
        } catch {
          /* ignore */
        }
        return next
      })
    },
    [storageKey, defaults],
  )

  return { isOpen, toggle, setOpen, openMap }
}
