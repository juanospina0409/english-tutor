import { useCallback, useEffect, useState, type FormEvent, type ReactNode } from 'react'

import { api, UNAUTHORIZED } from '../api/client'

export const RETRY_MS = 2000

type Status = { required: boolean; ok: boolean }
type Api = { authStatus: () => Promise<Status>; login: (token: string) => Promise<unknown> }

/** Asks for the access key when the server has one (APP_TOKEN, a server in the cloud).
 *  On this PC there is none: the app opens as before. While the server does not answer
 *  it keeps retrying, like StartupGate. */
export function AuthGate({ children, client = api }: { children: ReactNode; client?: Api }) {
  const [state, setState] = useState<'checking' | 'login' | 'open'>('checking')
  const [check, setCheck] = useState(0)

  useEffect(() => {
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined
    const ask = () => {
      client.authStatus()
        .then((s) => { if (!cancelled) setState(s.ok ? 'open' : 'login') })
        .catch(() => { if (!cancelled) timer = setTimeout(ask, RETRY_MS) })
    }
    ask()
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
  }, [client, check])

  useEffect(() => {
    const again = () => setCheck((n) => n + 1)
    window.addEventListener(UNAUTHORIZED, again)
    return () => window.removeEventListener(UNAUTHORIZED, again)
  }, [])

  const loggedIn = useCallback(() => setState('open'), [])

  if (state === 'open') return <>{children}</>
  return (
    <main className="app startup" aria-busy={state === 'checking'}>
      <h1>English Tutor</h1>
      {state === 'checking' ? (
        <>
          <div className="spinner" aria-hidden="true" />
          <p role="status">Conectando con el tutor…</p>
        </>
      ) : (
        <LoginForm login={client.login} onDone={loggedIn} />
      )}
    </main>
  )
}

function LoginForm({ login, onDone }: { login: Api['login']; onDone: () => void }) {
  const [token, setToken] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    login(token)
      .then(onDone)
      .catch((e: Error) => {
        setError(e.message.startsWith('401') ? 'Clave incorrecta.' : 'No se pudo conectar. Inténtalo de nuevo.')
        setBusy(false)
      })
  }

  return (
    <form className="login" onSubmit={submit}>
      <label>
        Clave de acceso
        <input type="password" autoComplete="current-password" required autoFocus
          value={token} onChange={(e) => setToken(e.target.value)} />
      </label>
      <p className="form-hint">La que pusiste en APP_TOKEN en el .env del servidor. Este dispositivo la recuerda.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <button type="submit" disabled={busy || !token.trim()}>{busy ? 'Entrando…' : 'Entrar'}</button>
    </form>
  )
}
