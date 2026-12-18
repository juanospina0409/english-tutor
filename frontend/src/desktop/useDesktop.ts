import { useState } from 'react'

import { hideWindow, isDesktop, setCompact, shutDown, storedCompact } from './window'

/** Window state for the desktop app; in a browser: not desktop, never compact. */
export function useDesktop(onError: (message: string) => void) {
  const desktop = isDesktop()
  const [compact, setCompactState] = useState(storedCompact)

  const toggleCompact = () => {
    const next = !compact
    setCompactState(next)
    setCompact(next).catch((e: Error) => onError(`No se pudo cambiar la vista: ${e.message}`))
  }
  const hide = () => {
    hideWindow().catch((e: Error) => onError(`No se pudo ocultar: ${e.message}`))
  }
  const shutdown = () => {
    if (!window.confirm('¿Apagar English Tutor? Se detiene el tutor (libera la memoria) y se cierra la app.')) return
    shutDown().catch((e: Error) => onError(`No se pudo apagar: ${e.message}`))
  }
  return { desktop, compact, toggleCompact, hide, shutdown }
}
