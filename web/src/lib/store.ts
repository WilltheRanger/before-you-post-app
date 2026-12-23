import { useSyncExternalStore } from 'react'

/*
  A value kept in localStorage that components can read and follow. Each read returns the same
  object until it changes, so React only renders again on a real change; another tab's change comes
  in through the storage event. Storage can be blocked (an embedded preview, a private window):
  then the value lives for this visit only.
*/
export function createStore<T>(key: string, fallback: T, parse: (raw: unknown) => T) {
  let cache: T | undefined
  const listeners = new Set<() => void>()

  const read = (): T => {
    if (cache !== undefined) return cache
    try {
      const raw = localStorage.getItem(key)
      cache = raw === null ? fallback : parse(JSON.parse(raw))
    } catch {
      cache = fallback
    }
    return cache
  }

  const write = (value: T) => {
    cache = value
    try {
      localStorage.setItem(key, JSON.stringify(value))
    } catch {
      // kept for this visit only
    }
    listeners.forEach((l) => l())
  }

  // Another tab's change is read again even while nothing on this page follows the value, so that a
  // save made here adds to the list as it is now.
  if (typeof addEventListener === 'function')
    addEventListener('storage', (e) => {
      if (e.key === key || e.key === null) cache = undefined
    })

  const subscribe = (listener: () => void) => {
    listeners.add(listener)
    const onStorage = (e: StorageEvent) => {
      if (e.key !== key && e.key !== null) return
      cache = undefined
      listener()
    }
    addEventListener('storage', onStorage)
    return () => {
      listeners.delete(listener)
      removeEventListener('storage', onStorage)
    }
  }

  const use = () => useSyncExternalStore(subscribe, read, () => fallback)

  return { read, write, use }
}

export const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v)
