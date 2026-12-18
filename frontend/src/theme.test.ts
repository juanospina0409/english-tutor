import { afterEach, describe, expect, it, vi } from 'vitest'

const invoke = vi.fn().mockResolvedValue(undefined)
vi.mock('@tauri-apps/api/core', () => ({ invoke: (...args: unknown[]) => invoke(...args) }))

import { currentTheme, initTheme, setTheme } from './theme'

describe('theme', () => {
  afterEach(() => {
    delete (window as { __TAURI_INTERNALS__?: unknown }).__TAURI_INTERNALS__
    delete document.documentElement.dataset.theme
    localStorage.clear()
    vi.clearAllMocks()
  })

  it('follows the system until the learner chooses', () => {
    initTheme()
    expect(document.documentElement.dataset.theme).toBeUndefined()
    expect(currentTheme()).toBe('light') // jsdom: no dark system theme
  })

  it('remembers the choice and applies it on the next start', () => {
    setTheme('dark')
    expect(document.documentElement.dataset.theme).toBe('dark')
    delete document.documentElement.dataset.theme
    initTheme()
    expect(document.documentElement.dataset.theme).toBe('dark')
    expect(currentTheme()).toBe('dark')
    expect(invoke).not.toHaveBeenCalled() // not the desktop app
  })

  it('on the desktop the window takes the theme too', () => {
    Object.assign(window, { __TAURI_INTERNALS__: {} })
    setTheme('light')
    expect(invoke).toHaveBeenCalledWith('set_theme', { theme: 'light' })
  })
})
