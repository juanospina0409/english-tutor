import { afterEach, describe, expect, it } from 'vitest'

import { isAndroidApp, rememberAndroidApp } from './android'

describe('Android app detection', () => {
  afterEach(() => {
    localStorage.clear()
    window.history.replaceState(null, '', '/')
  })

  it('a plain browser is not the app', () => {
    rememberAndroidApp()
    expect(isAndroidApp()).toBe(false)
  })

  it('the app opens the interface flagged, and the flag stays after it leaves the address', () => {
    window.history.replaceState(null, '', '/?app=android&x=1#top')
    rememberAndroidApp()
    expect(isAndroidApp()).toBe(true)
    expect(window.location.search).toBe('?x=1')
    expect(window.location.hash).toBe('#top')
    rememberAndroidApp() // next start, without the flag in the address
    expect(isAndroidApp()).toBe(true)
  })
})
