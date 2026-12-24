import { useEffect, useState } from 'react'

import { api } from '../api/client'
import type { ProviderStatus } from '../types'

/** Fired after a key is saved or removed in the app: the chain changed, reload it now. */
export const KEYS_CHANGED = 'tutor:keys-changed'

/** Polls the LLM chain so the UI knows which cloud providers are cooling down. */
export function useProviderStatus(intervalMs = 15000): ProviderStatus[] {
  const [status, setStatus] = useState<ProviderStatus[]>([])

  useEffect(() => {
    let alive = true
    const load = () =>
      api
        .providerStatus()
        .then((s) => alive && setStatus(s))
        .catch(() => alive && setStatus([]))
    load()
    const timer = window.setInterval(load, intervalMs)
    window.addEventListener(KEYS_CHANGED, load)
    return () => {
      alive = false
      window.clearInterval(timer)
      window.removeEventListener(KEYS_CHANGED, load)
    }
  }, [intervalMs])

  return status
}
