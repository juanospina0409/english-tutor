import assert from 'node:assert/strict'
import { test } from 'node:test'

import { appUrl, isNewer, newerApk, normalizeServer } from './logic.js'

test('a bare domain becomes an https origin', () => {
  assert.deepEqual(normalizeServer('  mitutor.duckdns.org/  '), { url: 'https://mitutor.duckdns.org' })
  assert.deepEqual(normalizeServer('https://mitutor.duckdns.org/some/path?x=1'), { url: 'https://mitutor.duckdns.org' })
  assert.deepEqual(normalizeServer('https://pc.tail1234.ts.net:8443'), { url: 'https://pc.tail1234.ts.net:8443' })
})

test('only https servers are accepted', () => {
  assert.match(normalizeServer('http://192.168.1.10:5173').error, /https/)
  assert.match(normalizeServer('').error, /Escribe/)
  assert.match(normalizeServer('https://').error, /no es válida/)
  assert.match(normalizeServer('https://user:pass@host.org').error, /usuario/)
})

test('the interface is opened flagged as the Android app', () => {
  assert.equal(appUrl('https://mitutor.duckdns.org'), 'https://mitutor.duckdns.org/?app=android')
})

test('versions compare by number, not as text', () => {
  assert.equal(isNewer('v0.10.0', '0.9.9'), true)
  assert.equal(isNewer('v0.2.1', '0.2.1'), false)
  assert.equal(isNewer('v0.2.0', '0.2.1'), false)
  assert.equal(isNewer('v1.0.0-rc.1', '0.2.1'), false) // pre-releases are never offered
  assert.equal(isNewer('nonsense', '0.2.1'), false)
})

test('a newer release offers its APK, if it has one', () => {
  const release = {
    tag_name: 'v0.3.0',
    assets: [
      { name: 'English.Tutor_0.3.0_x64-setup.exe', browser_download_url: 'https://github.com/x/setup.exe' },
      { name: 'english-tutor-0.3.0.apk', browser_download_url: 'https://github.com/x/app.apk' },
    ],
  }
  assert.deepEqual(newerApk(release, '0.2.1'), { version: '0.3.0', url: 'https://github.com/x/app.apk' })
  assert.equal(newerApk(release, '0.3.0'), null)
  assert.equal(newerApk({ ...release, assets: release.assets.slice(0, 1) }, '0.2.1'), null)
  assert.equal(newerApk(null, '0.2.1'), null)
})
