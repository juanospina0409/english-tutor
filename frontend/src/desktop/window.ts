/** The desktop app (Tauri, see desktop/) shows this same page in a floating window.
 *  In a browser none of this is available and the app works as before. */
import { invoke } from '@tauri-apps/api/core'
import { getCurrentWindow, LogicalSize } from '@tauri-apps/api/window'

export const COMPACT_SIZE = { width: 380, height: 640 }
export const FULL_SIZE = { width: 900, height: 900 }
const COMPACT_KEY = 'english-tutor:compact'

/** A newer version of the desktop app, published on GitHub Releases. */
export interface AppUpdate {
  version: string
  notes: string | null
}

export function isDesktop(): boolean {
  return typeof window !== 'undefined' && '__TAURI_INTERNALS__' in window
}

/** Only the conversation (compact) or everything (full). Desktop only: compact by default. */
export function storedCompact(): boolean {
  return isDesktop() && localStorage.getItem(COMPACT_KEY) !== 'false'
}

export async function setCompact(compact: boolean): Promise<void> {
  localStorage.setItem(COMPACT_KEY, String(compact))
  const size = compact ? COMPACT_SIZE : FULL_SIZE
  await getCurrentWindow().setSize(new LogicalSize(size.width, size.height))
}

/** Back to the tray icon (or Ctrl+Shift+E) to show it again. */
export async function hideWindow(): Promise<void> {
  await getCurrentWindow().hide()
}

/** Stops the tutor's containers (frees the RAM) and closes the app (desktop/src-tauri). */
export async function shutDown(): Promise<void> {
  await invoke('shutdown')
}

/** null: up to date. Older desktop apps lack the command: treated as up to date. */
export async function checkUpdate(): Promise<AppUpdate | null> {
  return (await invoke<AppUpdate | null>('check_update')) ?? null
}

/** Downloads, installs and restarts the desktop app: it does not come back. */
export async function installUpdate(): Promise<void> {
  await invoke('install_update')
}
