/** Light or dark. Until the learner picks one, the app follows the system's. */
import { invoke } from '@tauri-apps/api/core'

import { isDesktop } from './desktop/window'

export type Theme = 'light' | 'dark'
const THEME_KEY = 'english-tutor:theme'

export function storedTheme(): Theme | null {
  const value = localStorage.getItem(THEME_KEY)
  return value === 'light' || value === 'dark' ? value : null
}

export function systemTheme(): Theme {
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function currentTheme(): Theme {
  return storedTheme() ?? systemTheme()
}

/** On the desktop the window takes the theme too, for its startup page and native dialogs.
 *  An older desktop app lacks the command: nothing happens. */
function syncWindow(theme: Theme): void {
  if (isDesktop()) invoke('set_theme', { theme }).catch(() => undefined)
}

/** Before the first render, so the page does not flash in the other theme. */
export function initTheme(): void {
  const theme = storedTheme()
  if (!theme) return
  document.documentElement.dataset.theme = theme
  syncWindow(theme)
}

/** Remembers the choice. */
export function setTheme(theme: Theme): void {
  localStorage.setItem(THEME_KEY, theme)
  document.documentElement.dataset.theme = theme
  syncWindow(theme)
}
