import { useEffect, useState } from 'react'

import { currentTheme, setTheme, storedTheme, type Theme } from '../theme'

/** The theme in use and a toggle between light and dark. */
export function useTheme() {
  const [theme, setThemeState] = useState<Theme>(currentTheme)

  // Until the learner picks one, follow the system when it changes.
  useEffect(() => {
    const media = window.matchMedia?.('(prefers-color-scheme: dark)')
    if (!media) return
    const onChange = () => {
      if (!storedTheme()) setThemeState(media.matches ? 'dark' : 'light')
    }
    media.addEventListener('change', onChange)
    return () => media.removeEventListener('change', onChange)
  }, [])

  const toggleTheme = () => {
    const next: Theme = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
    setThemeState(next)
  }
  return { theme, toggleTheme }
}
