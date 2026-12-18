import { afterEach, describe, expect, it, vi } from 'vitest'

const setSize = vi.fn().mockResolvedValue(undefined)
const hide = vi.fn().mockResolvedValue(undefined)
const invoke = vi.fn().mockResolvedValue(undefined)
vi.mock('@tauri-apps/api/core', () => ({ invoke: (cmd: string) => invoke(cmd) }))
vi.mock('@tauri-apps/api/window', () => ({
  getCurrentWindow: () => ({ setSize, hide }),
  LogicalSize: class { constructor(public width: number, public height: number) {} },
}))

import { COMPACT_SIZE, FULL_SIZE, hideWindow, isDesktop, setCompact, shutDown, storedCompact } from './window'

const asDesktop = () => Object.assign(window, { __TAURI_INTERNALS__: {} })

describe('desktop window', () => {
  afterEach(() => {
    delete (window as { __TAURI_INTERNALS__?: unknown }).__TAURI_INTERNALS__
    localStorage.clear()
    vi.clearAllMocks()
  })

  it('in a browser it is not desktop and never compact', () => {
    expect(isDesktop()).toBe(false)
    expect(storedCompact()).toBe(false)
  })

  it('on the desktop it starts compact and remembers the chosen view', async () => {
    asDesktop()
    expect(storedCompact()).toBe(true)
    await setCompact(false)
    expect(setSize).toHaveBeenCalledWith(FULL_SIZE)
    expect(storedCompact()).toBe(false)
    await setCompact(true)
    expect(setSize).toHaveBeenLastCalledWith(COMPACT_SIZE)
    expect(storedCompact()).toBe(true)
  })

  it('shuts down through the desktop app', async () => {
    await shutDown()
    expect(invoke).toHaveBeenCalledWith('shutdown')
  })

  it('hides the window', async () => {
    await hideWindow()
    expect(hide).toHaveBeenCalled()
  })
})
