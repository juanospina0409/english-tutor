import type {
  ApiKeys,
  GlossaryEntry,
  KeyProvider,
  Progress,
  Profile,
  ProviderStatus,
  Session,
  SessionReport,
  StartSessionInput,
  TranslateResponse,
  TurnResponse,
} from '../types'

/** Fired when the server asks for the login again (APP_TOKEN set, cookie gone). */
export const UNAUTHORIZED = 'tutor:unauthorized'

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (response.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED))
  if (!response.ok) {
    const body = await response.json().catch(() => ({}))
    const detail = typeof body.detail === 'string' ? body.detail : response.statusText
    throw new Error(`${response.status}: ${detail}`)
  }
  return response.json() as Promise<T>
}

export const api = {
  /** required: the server has a login (APP_TOKEN). ok: this browser is logged in. */
  authStatus: () => request<{ required: boolean; ok: boolean }>('/auth'),
  login: (token: string) =>
    request<{ ok: boolean }>('/login', { method: 'POST', body: JSON.stringify({ token }) }),
  /** The Gemini/Groq keys entered in the app: where each comes from, never the key. */
  keys: () => request<ApiKeys>('/keys'),
  /** Checked with the provider before it is stored (400: refused, 502: not reachable). */
  saveKey: (provider: KeyProvider, key: string) =>
    request<ApiKeys>(`/keys/${provider}`, { method: 'PUT', body: JSON.stringify({ key }) }),
  deleteKey: (provider: KeyProvider) => request<ApiKeys>(`/keys/${provider}`, { method: 'DELETE' }),
  startSession: (input: StartSessionInput) =>
    request<Session>('/sessions', { method: 'POST', body: JSON.stringify(input) }),
  sendTurn: (sessionId: string, text: string) =>
    request<TurnResponse>(`/sessions/${sessionId}/turns`, {
      method: 'POST',
      body: JSON.stringify({ text }),
    }),
  providerStatus: () => request<ProviderStatus[]>('/llm/status'),
  /** Whether the voice models finished loading after a start. */
  ready: () => request<{ speech: boolean }>('/ready'),
  /** Waits for the session's pending cards, then scores it. */
  endSession: (sessionId: string) =>
    request<SessionReport>(`/sessions/${sessionId}/end`, { method: 'POST' }),
  /** Deletes the session with everything said in it (tests, false starts). */
  discardSession: async (sessionId: string): Promise<void> => {
    const response = await fetch(`/api/sessions/${sessionId}`, { method: 'DELETE' })
    if (!response.ok) throw new Error(`${response.status}: ${response.statusText}`)
  },
  /** null until the learner answers the questions asked before the first session. */
  profile: () => request<Profile | null>('/profile'),
  saveProfile: (profile: Profile) =>
    request<Profile>('/profile', { method: 'PUT', body: JSON.stringify(profile) }),
  progress: () => request<Progress>('/progress'),
  glossary: () => request<GlossaryEntry[]>('/glossary'),
  translate: (text: string) =>
    request<TranslateResponse>('/translate', { method: 'POST', body: JSON.stringify({ text }) }),
  /** A word or phrase in the tutor's voice (WAV). speed < 1 is slower. */
  speak: async (text: string, speed = 1): Promise<Blob> => {
    const response = await fetch('/api/speak', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, speed }),
    })
    if (!response.ok) throw new Error(`${response.status}: ${response.statusText}`)
    return response.blob()
  },
}
