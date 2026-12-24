/** Inside the Android app (android/): its start page opens this interface with ?app=android.
 *  The WebView keeps its own storage, so Chrome on the same phone is still just a browser. */
const FLAG = 'tutor.androidApp'

/** The app's own start page, bundled in the APK (android/ui/index.html). Tauri serves its
 *  files at this address inside the app; ?change opens the server form. */
export const ANDROID_START = 'http://tauri.localhost/?change=1'

/** Called once at startup: remembers the flag and takes it out of the address bar. */
export function rememberAndroidApp(): void {
  const url = new URL(window.location.href)
  if (url.searchParams.get('app') !== 'android') return
  localStorage.setItem(FLAG, '1')
  url.searchParams.delete('app')
  window.history.replaceState(null, '', url.pathname + url.search + url.hash)
}

export function isAndroidApp(): boolean {
  return localStorage.getItem(FLAG) === '1'
}
