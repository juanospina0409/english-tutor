// Pure helpers of the start page (index.html), tested with `npm test` (node --test).

/** The server address as the app stores it: "https://host[:port]", or an error to show.
 *  Only HTTPS: Android lets a page use the microphone only on a secure origin. */
export function normalizeServer(input) {
  let text = String(input ?? '').trim()
  if (!text) return { error: 'Escribe la dirección de tu servidor.' }
  if (!/^[a-z][a-z0-9+.-]*:\/\//i.test(text)) text = `https://${text}`
  let url
  try {
    url = new URL(text)
  } catch {
    return { error: 'Esa dirección no es válida. Ejemplo: mitutor.duckdns.org' }
  }
  if (url.protocol !== 'https:') {
    return { error: 'Tiene que empezar por https:// (el micrófono solo funciona con HTTPS).' }
  }
  if (url.username || url.password) return { error: 'La dirección no puede llevar usuario ni contraseña.' }
  return { url: url.origin }
}

/** The interface on the server; app=android tells it it runs inside this app. */
export function appUrl(server) {
  return `${server}/?app=android`
}

function parts(version) {
  const match = /^v?(\d+)\.(\d+)\.(\d+)$/.exec(String(version ?? '').trim())
  return match ? match.slice(1).map(Number) : null
}

/** Whether a release tag (v1.2.3) is newer than the running version (1.2.3). */
export function isNewer(tag, current) {
  const a = parts(tag)
  const b = parts(current)
  if (!a || !b) return false
  for (let i = 0; i < 3; i++) {
    if (a[i] !== b[i]) return a[i] > b[i]
  }
  return false
}

/** The newer APK in a GitHub "latest release" answer, or null. */
export function newerApk(release, current) {
  if (!release || !isNewer(release.tag_name, current)) return null
  const asset = (release.assets ?? []).find((a) => String(a.name).endsWith('.apk'))
  return asset ? { version: release.tag_name.replace(/^v/, ''), url: asset.browser_download_url } : null
}
