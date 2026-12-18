import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { FrameHandler } from '../audio/mic'
import { TutorPlayer } from '../audio/player'
import { ECHO_TAIL_MS, VoiceClient } from './client'
import type { ServerEvent } from './protocol'

class FakeSocket {
  static OPEN = 1
  readyState = 1
  binaryType = ''
  sent: Array<string | ArrayBuffer> = []
  onopen: (() => void) | null = null
  onclose: (() => void) | null = null
  onmessage: ((m: { data: unknown }) => void) | null = null
  send(data: string | ArrayBuffer) { this.sent.push(data) }
  close() { this.onclose?.() }
  json() { return this.sent.filter((d) => typeof d === 'string').map((d) => JSON.parse(d as string)) }
  frames() { return this.sent.filter((d) => typeof d !== 'string').length }
}

function setup() {
  vi.stubGlobal('WebSocket', FakeSocket)
  const socket = new FakeSocket()
  let mic: FrameHandler = () => {}
  const events: ServerEvent[] = []
  const player = new TutorPlayer(() => {}, { play: () => Promise.resolve(), pause() {} } as never)
  let now = 10_000
  const phrase = { src: '', play: () => Promise.resolve() } as unknown as HTMLAudioElement
  const client = new VoiceClient({
    createAudio: () => phrase,
    url: 'ws://x', player,
    openMic: async (onFrame) => { mic = onFrame; return () => {} },
    onEvent: (e) => events.push(e),
    onConnection: () => {},
    createSocket: () => socket as unknown as WebSocket,
    now: () => now,
  })
  client.connect()
  socket.onopen?.()
  const frame = () => mic(new ArrayBuffer(1024))
  const tick = (ms: number) => { now += ms }
  return { client, socket, events, player, frame, tick, phrase }
}

beforeEach(() => vi.unstubAllGlobals())

describe('VoiceClient', () => {
  it('announces the mode on connect and sends audio only while push-to-talk is held', async () => {
    const { client, socket, frame } = setup()
    await client.pttDown()
    frame(); frame()
    client.pttUp()
    frame()
    expect(socket.json()).toEqual([
      { type: 'mode', mode: 'ptt' }, { type: 'ptt_start' }, { type: 'ptt_stop' },
    ])
    expect(socket.frames()).toBe(2)
  })

  it('hands-free mutes the mic while the tutor answers and just after it speaks', async () => {
    const { client, socket, frame, tick } = setup()
    client.setMode('handsfree')
    await client.setHandsFree(true)
    frame()
    socket.onmessage?.({ data: JSON.stringify({ type: 'final', text: 'Hi' }) })
    frame() // waiting for the reply
    socket.onmessage?.({ data: JSON.stringify({ type: 'audio_end' }) })
    client.setTutorSpeaking(true)
    frame() // tutor talking
    client.setTutorSpeaking(false)
    frame() // echo tail
    tick(ECHO_TAIL_MS)
    frame()
    expect(socket.frames()).toBe(2)
  })

  it('hands-free stays deaf while the tutor opens the conversation', async () => {
    const { client, socket, frame, tick } = setup()
    client.setMode('handsfree')
    await client.setHandsFree(true)
    socket.onmessage?.({ data: JSON.stringify({ type: 'opening' }) })
    frame() // the tutor is preparing its first words
    socket.onmessage?.({ data: JSON.stringify({ type: 'reply', text: 'Hi Ana!' }) })
    frame()
    socket.onmessage?.({ data: JSON.stringify({ type: 'audio_end' }) })
    tick(ECHO_TAIL_MS)
    frame()
    expect(socket.frames()).toBe(1)
  })

  it('paused hands-free sends nothing', async () => {
    const { client, socket, frame } = setup()
    client.setMode('handsfree')
    frame()
    expect(socket.frames()).toBe(0)
  })

  it('plays audio packets and forwards JSON events', () => {
    const { socket, events, player } = setup()
    const enqueue = vi.spyOn(player, 'enqueue').mockImplementation(() => {})
    const header = new TextEncoder().encode(JSON.stringify({ index: 0, text: 'Hi.' }))
    const packet = new Uint8Array(4 + header.length + 3)
    new DataView(packet.buffer).setUint32(0, header.length)
    packet.set(header, 4)
    packet.set([1, 2, 3], 4 + header.length)
    socket.onmessage?.({ data: packet.buffer })
    socket.onmessage?.({ data: JSON.stringify({ type: 'partial', text: 'I am' }) })
    expect(enqueue).toHaveBeenCalledOnce()
    expect((enqueue.mock.calls[0][0] as Blob).size).toBe(3)
    expect(events).toEqual([{ type: 'partial', text: 'I am' }])
  })

  it('typed text cuts the tutor off and is sent as a turn', () => {
    const { client, socket, player } = setup()
    const stop = vi.spyOn(player, 'stop')
    client.sendText('Hello')
    expect(stop).toHaveBeenCalled()
    expect(socket.json().at(-1)).toEqual({ type: 'text', text: 'Hello' })
  })

  it('interrupting the tutor mid-reply tells the server and lets the learner talk at once', async () => {
    const { client, socket, player } = setup()
    const stop = vi.spyOn(player, 'stop')
    socket.onmessage?.({ data: JSON.stringify({ type: 'final', text: 'Hi', seq: 1 }) })
    await client.pttDown() // still thinking: nothing to interrupt, no recording
    socket.onmessage?.({ data: JSON.stringify({ type: 'reply', text: 'Hello! How are you?' }) })
    await client.pttDown() // tutor speaking: cut it off and record
    expect(stop).toHaveBeenCalled()
    expect(socket.json().slice(1)).toEqual([{ type: 'interrupt' }, { type: 'ptt_start' }])
    expect(client.recording).toBe(true)
  })

  it('stopping after the reply was fully sent only silences the player', () => {
    const { client, socket } = setup()
    socket.onmessage?.({ data: JSON.stringify({ type: 'final', text: 'Hi', seq: 1 }) })
    socket.onmessage?.({ data: JSON.stringify({ type: 'reply', text: 'Hello!' }) })
    socket.onmessage?.({ data: JSON.stringify({ type: 'audio_end' }) })
    client.stopTutor()
    expect(socket.json().map((m) => m.type)).toEqual(['mode'])
  })

  it('a word from the card plays with hands-free deaf until it ends', async () => {
    const { client, socket, frame, tick, phrase } = setup()
    vi.stubGlobal('URL', { createObjectURL: () => 'blob:word', revokeObjectURL: vi.fn() })
    client.setMode('handsfree')
    await client.setHandsFree(true)
    await client.sayPhrase(new Blob(['wav']))
    expect(phrase.src).toBe('blob:word')
    frame() // the word coming back through the microphone
    phrase.onended?.(new Event('ended'))
    tick(ECHO_TAIL_MS)
    frame()
    expect(socket.frames()).toBe(1)
  })
})
