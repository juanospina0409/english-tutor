import { useEffect, useState } from 'react'

import type { ConfirmOptions } from '../components/ConfirmDialog'
import {
  checkUpdate, hideWindow, installUpdate, isDesktop, setCompact, shutDown, storedCompact,
  type AppUpdate,
} from './window'

type Confirm = (options: ConfirmOptions) => Promise<boolean>

/** The newer version on GitHub Releases, if any, and how to install it (desktop only). */
function useAppUpdate(desktop: boolean, onError: (message: string) => void, confirm: Confirm) {
  const [update, setUpdate] = useState<AppUpdate | null>(null)
  const [updating, setUpdating] = useState(false)

  // Once per launch; without internet, or before the first release, there is simply none.
  useEffect(() => {
    if (!desktop) return
    let alive = true
    checkUpdate()
      .then((found) => alive && setUpdate(found))
      .catch(() => undefined)
    return () => {
      alive = false
    }
  }, [desktop])

  const install = async () => {
    if (!update) return
    const ok = await confirm({
      title: `Actualizar a la versión ${update.version}`,
      message: 'La app se descarga, se instala y vuelve a abrirse sola. Tus sesiones y tu progreso no cambian.',
      confirmLabel: 'Actualizar',
    })
    if (!ok) return
    setUpdating(true)
    // The command answers with a plain string when it fails.
    installUpdate().catch((e: unknown) => {
      setUpdating(false)
      onError(`No se pudo actualizar: ${e instanceof Error ? e.message : String(e)}`)
    })
  }
  return { update, updating, install }
}

/** Window state for the desktop app; in a browser: not desktop, never compact. */
export function useDesktop(onError: (message: string) => void, confirm: Confirm) {
  const desktop = isDesktop()
  const [compact, setCompactState] = useState(storedCompact)
  const updates = useAppUpdate(desktop, onError, confirm)

  const toggleCompact = () => {
    const next = !compact
    setCompactState(next)
    setCompact(next).catch((e: Error) => onError(`No se pudo cambiar la vista: ${e.message}`))
  }
  const hide = () => {
    hideWindow().catch((e: Error) => onError(`No se pudo ocultar: ${e.message}`))
  }
  const shutdown = async () => {
    const ok = await confirm({
      title: '¿Apagar English Tutor?',
      message: 'Se detiene el tutor (libera la memoria) y se cierra la app.',
      confirmLabel: 'Apagar',
      danger: true,
    })
    if (ok) shutDown().catch((e: Error) => onError(`No se pudo apagar: ${e.message}`))
  }
  return { desktop, compact, toggleCompact, hide, shutdown, ...updates }
}
