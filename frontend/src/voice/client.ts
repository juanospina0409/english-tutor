import type { FrameHandler, StopMic } from '../audio/mic'
import type { TutorPlayer } from '../audio/player'
import { parseAudioPacket, type ServerEvent, type VoiceMode } from './protocol'

/** Pause after the tutor stops talking before hands-free listens again (echo tail). */
export const ECHO_TAIL_MS = 400

export interface VoiceDeps {
  url: string
  openMic: (onFrame: FrameHandler) => Promise<StopMic>
  player: TutorPlayer
  onEvent: (event: ServerEvent) => void
  onConnection: (connected: boolean) => void
  createSocket?: (url: string) => WebSocket
  now?: () => number
  createAudio?: () => HTMLAudioElement
}

/** One spoken conversation: WebSocket, microphone and tutor playback. No React here. */
export class VoiceClient {
  mode: VoiceMode = 'ptt'
  handsFree = false
  recording = false
  private busy = false
  private replied = false // the reply of the current turn arrived: the tutor is speaking
  private tutorSpeaking = false
  private quietSince = 0
  private socket: WebSocket | null = null
  private stopMic: StopMic | null = null
  private phraseAudio: HTMLAudioElement | null = null

  constructor(private readonly deps: VoiceDeps) {}

  /** A word or phrase from a feedback card. Counts as the tutor speaking, so hands-free
   *  does not send it back to the server as if the learner had said it. */
  async sayPhrase(wav: Blob): Promise<void> {
    this.deps.player.stop()
    this.phraseAudio ??= (this.deps.createAudio ?? (() => new Audio()))()
    const audio = this.phraseAudio
    const url = URL.createObjectURL(wav)
    const done = () => {
      URL.revokeObjectURL(url)
      this.setTutorSpeaking(false)
    }
    audio.onended = done
    audio.onerror = done
    audio.src = url
    this.setTutorSpeaking(true)
    try {
      await audio.play()
    } catch {
      done()
    }
  }

  connect(): void {
    const socket = (this.deps.createSocket ?? ((url) => new WebSocket(url)))(this.deps.url)
    socket.binaryType = 'arraybuffer'
    socket.onopen = () => {
      this.deps.onConnection(true)
      this.sendJson({ type: 'mode', mode: this.mode })
    }
    socket.onclose = () => {
      if (this.socket === socket) this.deps.onConnection(false)
    }
    socket.onmessage = (message: MessageEvent) => this.receive(message.data)
    this.socket = socket
  }

  close(): void {
    const socket = this.socket
    this.socket = null
    socket?.close()
    this.stopMic?.()
    this.stopMic = null
    this.deps.player.newReply()
  }

  setMode(mode: VoiceMode): void {
    this.mode = mode
    this.recording = false
    this.handsFree = false
    this.sendJson({ type: 'mode', mode })
  }

  async pttDown(): Promise<void> {
    if (this.recording) return
    this.stopTutor() // talking over the tutor cuts it off
    if (this.busy) return // still transcribing or thinking
    await this.ensureMic()
    this.recording = true
    this.sendJson({ type: 'ptt_start' })
  }

  pttUp(): void {
    if (!this.recording) return
    this.recording = false
    this.sendJson({ type: 'ptt_stop' })
  }

  async setHandsFree(on: boolean): Promise<void> {
    if (on) await this.ensureMic()
    this.handsFree = on
  }

  sendText(text: string): void {
    this.stopTutor()
    this.busy = true
    this.sendJson({ type: 'text', text })
  }

  replay(rate: number): void {
    this.deps.player.replay(rate)
  }

  /** Silence the tutor. While the server is still sending the reply, it is told to stop
   *  too, so the microphone opens now instead of after the whole reply is synthesised. */
  stopTutor(): void {
    this.deps.player.stop()
    if (this.busy && this.replied) {
      this.busy = false
      this.sendJson({ type: 'interrupt' })
    }
  }

  setTutorSpeaking(speaking: boolean): void {
    this.tutorSpeaking = speaking
    if (!speaking) this.quietSince = this.now()
  }

  /** Whether a microphone frame should go to the server right now. */
  shouldSend(): boolean {
    if (this.mode === 'ptt') return this.recording
    const echoTail = this.now() - this.quietSince < ECHO_TAIL_MS
    return this.handsFree && !this.busy && !this.tutorSpeaking && !echoTail
  }

  private async ensureMic(): Promise<void> {
    if (!this.stopMic) this.stopMic = await this.deps.openMic((frame) => this.onFrame(frame))
  }

  private onFrame(frame: ArrayBuffer): void {
    if (this.socket?.readyState === WebSocket.OPEN && this.shouldSend()) this.socket.send(frame)
  }

  private receive(data: ArrayBuffer | string): void {
    if (typeof data !== 'string') {
      this.deps.player.enqueue(parseAudioPacket(data).wav)
      return
    }
    const event = JSON.parse(data) as ServerEvent
    if (event.type === 'final' || event.type === 'opening') {
      this.busy = true
      this.replied = false
      this.deps.player.newReply()
    }
    if (event.type === 'reply') this.replied = true
    if (event.type === 'audio_end' || event.type === 'empty' || event.type === 'error') {
      this.busy = false
      this.deps.player.endReply()
    }
    this.deps.onEvent(event)
  }

  private sendJson(message: object): void {
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send(JSON.stringify(message))
  }

  private now(): number {
    return (this.deps.now ?? Date.now)()
  }
}
