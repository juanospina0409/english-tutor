import { useState, type FormEvent } from 'react'

import { isAndroidApp } from '../android'
import { api } from '../api/client'
import type { ApiKeys, KeyProvider, KeyState } from '../types'

/** What each key is for and where to get one. The address is shown as text too: the
 *  desktop window cannot open links in the browser. */
export const PROVIDERS: { id: KeyProvider; label: string; url: string; use: string }[] = [
  {
    id: 'gemini', label: 'Gemini', url: 'https://aistudio.google.com/apikey',
    use: 'Respuestas del tutor y explicaciones en español en la tarjeta de correcciones.',
  },
  {
    id: 'groq', label: 'Groq', url: 'https://console.groq.com/keys',
    use: 'Respuestas del tutor y transcripción de tu voz en la nube, más rápida que la local.',
  },
]

function describe(state: KeyState): string {
  if (state.source === 'app') return `Guardada en la app (${state.hint})`
  if (state.source === 'env') return `Configurada en el .env del servidor (${state.hint})`
  return 'Sin clave'
}

function errorText(error: Error): string {
  if (error.message.startsWith('400')) return 'Clave no válida: revisa que esté completa.'
  if (error.message.startsWith('502')) return 'No se pudo comprobar la clave. Inténtalo de nuevo.'
  return `No se pudo guardar: ${error.message}`
}

/** Runs a save or a removal: busy while it lasts, the error if it fails. */
function useKeyCall(onDone: (keys: ApiKeys) => void) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const run = (call: Promise<ApiKeys>) => {
    setBusy(true)
    setError(null)
    call
      .then(onDone)
      .catch((e: Error) => setError(errorText(e)))
      .finally(() => setBusy(false))
  }
  return { busy, error, run }
}

/** In the Android app a link would take its only window away from the tutor: the address
 *  is shown as text to open in the browser. */
function KeyHelp({ provider }: { provider: (typeof PROVIDERS)[number] }) {
  const address = provider.url.replace('https://', '')
  return (
    <p className="form-hint">
      {provider.use} Consíguela gratis en{' '}
      {isAndroidApp()
        ? <strong className="address">{address}</strong>
        : <a href={provider.url} target="_blank" rel="noreferrer">{address}</a>}
      .
    </p>
  )
}

function KeyField({ provider, state, onChange }: {
  provider: (typeof PROVIDERS)[number]
  state: KeyState
  onChange: (keys: ApiKeys) => void
}) {
  const [key, setKey] = useState('')
  const { busy, error, run } = useKeyCall((keys) => {
    setKey('')
    onChange(keys)
  })
  const save = (event: FormEvent) => {
    event.preventDefault()
    run(api.saveKey(provider.id, key.trim()))
  }

  return (
    <form className="key-field" onSubmit={save}>
      <label>
        <span className="key-head"><strong>{provider.label}</strong> <span className="form-hint">{describe(state)}</span></span>
        <input type="password" autoComplete="off" spellCheck={false} value={key}
          placeholder={state.source ? 'Pega una clave nueva para reemplazarla' : 'Pega tu clave'}
          onChange={(e) => setKey(e.target.value)} />
      </label>
      <KeyHelp provider={provider} />
      {error && <p className="error" role="alert">{error}</p>}
      <div className="form-actions">
        {state.source === 'app' && (
          <button type="button" className="secondary" disabled={busy}
            onClick={() => run(api.deleteKey(provider.id))}>
            Quitar
          </button>
        )}
        <button type="submit" disabled={busy || key.trim().length < 8}>
          {busy ? 'Comprobando…' : `Guardar ${provider.label}`}
        </button>
      </div>
    </form>
  )
}

interface Props {
  keys: ApiKeys
  onChange: (keys: ApiKeys) => void
  onDone?: () => void // absent while a key is required: there is no way around it
}

/** Gemini and Groq keys, entered once and kept encrypted on the server. */
export function KeysForm({ keys, onChange, onDone }: Props) {
  const anyKey = Object.values(keys.providers).some((p) => p.source !== null)
  return (
    <section className="picker profile-form keys-form" aria-labelledby="keys-title">
      <div>
        <h2 id="keys-title">{keys.required ? 'Conecta el tutor con una IA' : 'Claves de IA (opcional)'}</h2>
        <p className="form-hint">
          {keys.required
            ? 'Este servidor no tiene modelo local: el tutor necesita al menos una clave gratuita de Gemini o Groq para responder.'
            : 'Con una clave gratuita de Gemini o Groq el tutor responde más rápido y mejor. Sin claves funciona con el modelo local.'}
        </p>
        <p className="form-hint">
          Se guardan cifradas en tu servidor y nunca se vuelven a mostrar. Los planes gratuitos
          pueden usar lo que envías para mejorar sus productos.
        </p>
      </div>
      {PROVIDERS.map((p) => (
        <KeyField key={p.id} provider={p} state={keys.providers[p.id]} onChange={onChange} />
      ))}
      {onDone && (
        <div className="form-actions">
          <button type="button" className={anyKey ? '' : 'secondary'} onClick={onDone}>
            {anyKey ? 'Listo' : 'Omitir por ahora'}
          </button>
        </div>
      )}
    </section>
  )
}
