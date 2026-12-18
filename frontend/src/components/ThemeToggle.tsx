import type { Theme } from '../theme'

interface Props {
  theme: Theme
  onToggle: () => void
  className?: string
}

/** ☾ switches to dark mode, ☀ back to light. */
export function ThemeToggle({ theme, onToggle, className = 'theme-toggle' }: Props) {
  const label = theme === 'dark' ? 'Modo claro' : 'Modo oscuro'
  return (
    <button type="button" className={className} onClick={onToggle} title={label} aria-label={label}>
      {theme === 'dark' ? '☀' : '☾'}
    </button>
  )
}
