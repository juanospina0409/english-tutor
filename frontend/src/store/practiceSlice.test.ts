import { afterEach, describe, expect, it, vi } from 'vitest'

import { makeStore } from '.'
import { dispatchServerEvent, NOTHING_HEARD } from '../voice/events'
import {
  discardSession,
  endSession,
  finishSession,
  reportClosed,
  startSession,
  textSent,
  translateMessage,
} from './practiceSlice'

const SESSION = {
  id: 's1', scenario: 'travel', custom_topic: null, level: 'B1', focus: null, started_at: '2026-01-01T00:00:00Z',
}
const CARD = {
  spoken: true, reviewed: true, grammar: [{ wrong: 'go', right: 'went', why: '' }],
  natural: null, vocabulary: [], pronunciation: [],
}
const REPLY = {
  type: 'reply' as const, text: 'Welcome!', provider: 'ollama', is_local: true, fallbacks: [],
}

function mockFetch(...bodies: Array<{ status?: number; body: unknown }>) {
  const fn = vi.fn()
  for (const { status = 200, body } of bodies) {
    fn.mockResolvedValueOnce(new Response(JSON.stringify(body), { status }))
  }
  vi.stubGlobal('fetch', fn)
  return fn
}

async function started() {
  mockFetch({ body: SESSION })
  const store = makeStore()
  await store.dispatch(startSession({ scenario: 'travel', level: 'B1' }))
  return store
}

afterEach(() => vi.unstubAllGlobals())

describe('practice slice', () => {
  it('records what the learner said and the tutor reply with its provider', async () => {
    const store = await started()
    dispatchServerEvent(store.dispatch, { type: 'partial', text: 'Hel' })
    dispatchServerEvent(store.dispatch, { type: 'final', text: 'Hello', seq: 1 })
    expect(store.getState().practice.status).toBe('thinking')
    expect(store.getState().voice.partial).toBe('')
    dispatchServerEvent(store.dispatch, REPLY)

    const state = store.getState().practice
    expect(state.messages.map((m) => [m.role, m.text])).toEqual([
      ['user', 'Hello'], ['assistant', 'Welcome!'],
    ])
    expect(state.provider).toEqual({ name: 'ollama', isLocal: true })
    expect(state.status).toBe('idle')
  })

  it('the tutor opens the session: thinking, then its first message', async () => {
    const store = await started()
    dispatchServerEvent(store.dispatch, { type: 'opening' })
    expect(store.getState().practice.status).toBe('thinking')
    dispatchServerEvent(store.dispatch, { ...REPLY, text: 'Hi Ana! Ready for the trip?' })
    dispatchServerEvent(store.dispatch, { type: 'audio_end' })
    const state = store.getState().practice
    expect(state.messages.map((m) => [m.role, m.text])).toEqual([['assistant', 'Hi Ana! Ready for the trip?']])
    expect(state.status).toBe('idle')
  })

  it('an opening with nothing to say ends when the audio ends', async () => {
    const store = await started()
    dispatchServerEvent(store.dispatch, { type: 'opening' })
    dispatchServerEvent(store.dispatch, { type: 'audio_end' })
    expect(store.getState().practice.status).toBe('idle')
    expect(store.getState().practice.messages).toEqual([])
  })

  it('finishing a session waits for the report, then shows it until closed', async () => {
    const store = await started()
    const report = {
      turns: 2, spoken_turns: 2, words: 12, missing_cards: 0, top_errors: [], glossary: [],
      scores: { fluency: 70, pronunciation: 80, grammar: 60, vocabulary: null },
    }
    const fetch = mockFetch({ body: report })
    const done = store.dispatch(finishSession('s1'))
    expect(store.getState().practice.status).toBe('ending')
    expect(store.getState().practice.session).not.toBeNull() // the voice link stays open
    await done
    expect(fetch).toHaveBeenCalledWith('/api/sessions/s1/end', expect.objectContaining({ method: 'POST' }))
    const state = store.getState().practice
    expect(state.session).toBeNull()
    expect(state.report).toEqual(report)
    store.dispatch(reportClosed())
    expect(store.getState().practice.report).toBeNull()
  })

  it('discarding deletes the session on the server and goes home without a report', async () => {
    const store = await started()
    const fetch = vi.fn().mockResolvedValueOnce(new Response(null, { status: 204 }))
    vi.stubGlobal('fetch', fetch)
    await store.dispatch(discardSession('s1'))
    expect(fetch).toHaveBeenCalledWith('/api/sessions/s1', { method: 'DELETE' })
    const state = store.getState().practice
    expect(state.session).toBeNull()
    expect(state.report).toBeNull()
  })

  it('keeps the session if it could not be finished', async () => {
    const store = await started()
    mockFetch({ status: 500, body: { detail: 'boom' } })
    await store.dispatch(finishSession('s1'))
    const state = store.getState().practice
    expect(state.session).not.toBeNull()
    expect(state.status).toBe('idle')
    expect(state.error).toContain('No se pudo cerrar la sesión')
  })

  it('shows the server error and stops thinking', async () => {
    const store = await started()
    store.dispatch(textSent())
    dispatchServerEvent(store.dispatch, { type: 'error', detail: 'Ningún modelo respondió.' })
    const state = store.getState().practice
    expect(state.error).toBe('Ningún modelo respondió.')
    expect(state.status).toBe('idle')
  })

  it('asks to repeat when nothing was recognised', async () => {
    const store = await started()
    dispatchServerEvent(store.dispatch, { type: 'empty' })
    expect(store.getState().practice.error).toBe(NOTHING_HEARD)
    expect(store.getState().practice.messages).toHaveLength(0)
  })

  it('translates a phrase on demand and keeps which phrase it was', async () => {
    const store = await started()
    dispatchServerEvent(store.dispatch, { ...REPLY, text: 'Where are you going? Tell me.' })
    const fetch = mockFetch({ body: { translation: '¿A dónde vas?', provider: 'ollama' } })
    const pending = store.dispatch(translateMessage({ id: 1, source: 'Where are you going?' }))
    expect(store.getState().practice.messages[0].translation).toEqual({
      source: 'Where are you going?', text: null,
    })
    await pending
    expect(fetch).toHaveBeenCalledWith('/api/translate', expect.objectContaining({
      body: JSON.stringify({ text: 'Where are you going?' }),
    }))
    expect(store.getState().practice.messages[0].translation?.text).toBe('¿A dónde vas?')
  })

  it('drops the pending translation if it fails', async () => {
    const store = await started()
    dispatchServerEvent(store.dispatch, REPLY)
    mockFetch({ status: 503, body: { detail: 'no LLM available' } })
    await store.dispatch(translateMessage({ id: 1, source: 'Welcome!' }))
    expect(store.getState().practice.messages[0].translation).toBeUndefined()
    expect(store.getState().practice.error).toContain('No se pudo traducir')
  })

  it('attaches each feedback card to the learner turn with the same number', async () => {
    const store = await started()
    dispatchServerEvent(store.dispatch, { type: 'final', text: 'I go home', seq: 1 })
    dispatchServerEvent(store.dispatch, REPLY)
    dispatchServerEvent(store.dispatch, { type: 'final', text: 'Yes', seq: 2 })
    expect(store.getState().practice.messages[0].feedback).toEqual({ status: 'pending' })

    dispatchServerEvent(store.dispatch, { type: 'feedback', seq: 1, card: CARD })
    dispatchServerEvent(store.dispatch, { type: 'feedback', seq: 2, card: null })
    const [first, , second] = store.getState().practice.messages
    expect(first.feedback).toEqual({ status: 'ready', card: CARD })
    expect(second.feedback).toEqual({ status: 'failed' })
  })

  it('shows the pronunciation preview until the full card arrives, never after it', async () => {
    const store = await started()
    dispatchServerEvent(store.dispatch, { type: 'final', text: 'I go home', seq: 1 })
    const preview = { ...CARD, grammar: [], reviewed: false }
    dispatchServerEvent(store.dispatch, { type: 'feedback', seq: 1, card: preview, partial: true })
    expect(store.getState().practice.messages[0].feedback).toEqual({ status: 'partial', card: preview })

    dispatchServerEvent(store.dispatch, { type: 'feedback', seq: 1, card: CARD })
    dispatchServerEvent(store.dispatch, { type: 'feedback', seq: 1, card: preview, partial: true })
    expect(store.getState().practice.messages[0].feedback).toEqual({ status: 'ready', card: CARD })
  })

  it('a turn without reply gets no card instead of waiting forever', async () => {
    const store = await started()
    dispatchServerEvent(store.dispatch, { type: 'final', text: 'Hi', seq: 1 })
    dispatchServerEvent(store.dispatch, { type: 'error', detail: 'Ningún modelo respondió.' })
    expect(store.getState().practice.messages[0].feedback).toBeUndefined()
  })

  it('ending the session resets the state', async () => {
    const store = await started()
    store.dispatch(endSession())
    expect(store.getState().practice.session).toBeNull()
  })
})
