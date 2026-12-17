import { useEffect, useState, type ReactNode } from 'react'

import { api } from '../api/client'

export const POLL_MS = 2000

/** True once the backend answers and its voice models are loaded. Keeps polling while the
 *  backend is still starting (connection refused or a proxy error count as "not yet"). */
export function useBackendReady(poll = api.ready, every = POLL_MS): boolean {
  const [ready, setReady] = useState(false)
  useEffect(() => {
    if (ready) return
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    const check = () => {
      poll()
        .then((r) => r.speech)
        .catch(() => false)
        .then((ok) => {
          if (cancelled) return
          if (ok) setReady(true)
          else timer = setTimeout(check, every)
        })
    }
    check()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [ready, poll, every])
  return ready
}

/** Shows a loading screen until the tutor can listen and speak, then the app. */
export function StartupGate({ children, poll }: { children: ReactNode; poll?: () => Promise<{ speech: boolean }> }) {
  const ready = useBackendReady(poll)
  if (ready) return <>{children}</>
  return (
    <main className="app startup" aria-busy="true">
      <h1>English Tutor</h1>
      <div className="spinner" aria-hidden="true" />
      <p role="status">Cargando los modelos de voz…</p>
      <p className="hint">La primera vez tras encender el PC puede tardar uno o dos minutos.</p>
    </main>
  )
}
