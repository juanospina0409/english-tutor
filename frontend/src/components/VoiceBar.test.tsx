import { act, fireEvent, render, screen } from '@testing-library/react'
import { Provider } from 'react-redux'
import { describe, expect, it, vi } from 'vitest'

import { makeStore } from '../store'
import { connectionChanged, partialHeard } from '../store/voiceSlice'
import type { VoiceClient } from '../voice/client'
import { VoiceBar } from './VoiceBar'

function setup() {
  const store = makeStore()
  store.dispatch(connectionChanged(true))
  const client = {
    recording: false,
    handsFree: false,
    pttDown: vi.fn(async function (this: { recording: boolean }) { client.recording = true }),
    pttUp: vi.fn(() => { client.recording = false }),
    setMode: vi.fn(),
    setHandsFree: vi.fn(async (on: boolean) => { client.handsFree = on }),
  }
  render(<Provider store={store}><VoiceBar client={client as unknown as VoiceClient} /></Provider>)
  return { store, client }
}

describe('VoiceBar', () => {
  it('holding the button records and releasing sends', async () => {
    const { client } = setup()
    const mic = screen.getByRole('button', { name: /Mantén pulsado/ })
    fireEvent.pointerDown(mic)
    expect(await screen.findByRole('button', { name: /Suelta para enviar/ })).toBeInTheDocument()
    fireEvent.pointerUp(mic)
    expect(client.pttDown).toHaveBeenCalledOnce()
    expect(client.pttUp).toHaveBeenCalledOnce()
  })

  it('space bar works as push-to-talk, but not while typing', async () => {
    const { client } = setup()
    fireEvent.keyDown(window, { code: 'Space' })
    fireEvent.keyUp(window, { code: 'Space' })
    expect(client.pttDown).toHaveBeenCalledOnce()
    expect(client.pttUp).toHaveBeenCalledOnce()
    const input = document.body.appendChild(document.createElement('input'))
    fireEvent.keyDown(input, { code: 'Space' })
    expect(client.pttDown).toHaveBeenCalledOnce()
  })

  it('hands-free mode toggles the microphone', async () => {
    const { client } = setup()
    fireEvent.click(screen.getByRole('radio', { name: 'Manos libres' }))
    expect(client.setMode).toHaveBeenCalledWith('handsfree')
    fireEvent.click(screen.getByRole('button', { name: /Activar micrófono/ }))
    expect(await screen.findByRole('button', { name: /Pausar micrófono/ })).toBeInTheDocument()
    expect(screen.getByRole('status')).toHaveTextContent('Escuchando')
  })

  it('shows the live transcript while the learner speaks', () => {
    const { store } = setup()
    act(() => {
      store.dispatch(partialHeard("I'm comfortable"))
    })
    expect(screen.getByText(/I'm comfortable/)).toBeInTheDocument()
  })
})

describe('VoiceBar push-to-talk release', () => {
  it('captures the pointer so the release is not lost if the button moves', () => {
    const { client } = setup()
    const mic = screen.getByRole('button', { name: /Mantén pulsado/ })
    const capture = vi.fn()
    mic.setPointerCapture = capture
    fireEvent.pointerDown(mic, { pointerId: 7 })
    expect(capture).toHaveBeenCalledWith(7)
    fireEvent.pointerCancel(mic)
    expect(client.pttUp).toHaveBeenCalledOnce()
  })
})
