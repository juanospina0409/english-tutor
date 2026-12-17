import { useEffect, useState } from 'react'

import { api } from '../api/client'
import type { ProviderStatus } from '../types'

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
    return () => {
      alive = false
      window.clearInterval(timer)
    }
  }, [intervalMs])

  return status
}
