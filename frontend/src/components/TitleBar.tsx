import type { ReactNode } from 'react'

import type { Theme } from '../theme'
import { ThemeToggle } from './ThemeToggle'

interface Props {
  compact: boolean
  onToggleCompact: () => void
  onHide: () => void
  onShutdown: () => void
  theme: Theme
  onToggleTheme: () => void
  badge: ReactNode
}

/** Desktop only: the window has no frame, so this bar moves it and holds its buttons. */
export function TitleBar({ compact, onToggleCompact, onHide, onShutdown, theme, onToggleTheme, badge }: Props) {
  return (
    <div className="titlebar" data-tauri-drag-region>
      <h1 data-tauri-drag-region>English Tutor</h1>
      {badge}
      <span className="titlebar-buttons">
        <ThemeToggle theme={theme} onToggle={onToggleTheme} className="titlebar-button" />
        <button type="button" className="titlebar-button" onClick={onToggleCompact}
          title={compact ? 'Vista completa' : 'Vista compacta'}
          aria-label={compact ? 'Vista completa' : 'Vista compacta'}>
          {compact ? '⤢' : '⤡'}
        </button>
        <button type="button" className="titlebar-button" onClick={onHide}
          title="Ocultar (vuelve con el icono de la bandeja o Ctrl+Shift+E)" aria-label="Ocultar">
          –
        </button>
        <button type="button" className="titlebar-button shutdown" onClick={onShutdown}
          title="Apagar: detiene el tutor y cierra la app" aria-label="Apagar">
          ⏻
        </button>
      </span>
    </div>
  )
}
