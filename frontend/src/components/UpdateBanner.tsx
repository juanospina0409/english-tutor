import type { AppUpdate } from '../desktop/window'

interface Props {
  update: AppUpdate
  updating: boolean
  onInstall: () => void
}

/** Desktop only: a newer version of the app is on GitHub Releases. */
export function UpdateBanner({ update, updating, onInstall }: Props) {
  return (
    <div className="update-banner" role="status">
      <span>
        {updating ? `Descargando la versión ${update.version}…` : `Hay una versión nueva: ${update.version}`}
      </span>
      <button type="button" onClick={onInstall} disabled={updating}>
        {updating ? 'Actualizando…' : 'Actualizar'}
      </button>
    </div>
  )
}
