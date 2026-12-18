import type { Fallback, FeedbackCard } from '../types'

export type VoiceMode = 'ptt' | 'handsfree'

/** JSON messages the backend sends over /api/voice/{session}. */
export type ServerEvent =
  | { type: 'mode'; mode: VoiceMode }
  | { type: 'vad'; speaking: boolean }
  // The tutor starts the conversation; its reply and audio follow as for any turn.
  | { type: 'opening' }
  | { type: 'partial'; text: string }
  | { type: 'final'; text: string; seq: number }
  | { type: 'empty' }
  | { type: 'reply'; text: string; provider: string; is_local: boolean; fallbacks: Fallback[] }
  | { type: 'audio_end'; interrupted?: boolean }
  | { type: 'error'; detail: string }
  // Built between turns; card is null when it could not be built.
  | { type: 'feedback'; seq: number; card: FeedbackCard | null; partial?: boolean }

export interface AudioPacket {
  index: number
  text: string
  wav: Blob
}

/** Binary message = uint32 (big endian) header length + JSON header + WAV bytes. */
export function parseAudioPacket(data: ArrayBuffer): AudioPacket {
  const size = new DataView(data).getUint32(0)
  const header = JSON.parse(new TextDecoder().decode(data.slice(4, 4 + size)))
  return {
    index: header.index,
    text: header.text,
    wav: new Blob([data.slice(4 + size)], { type: 'audio/wav' }),
  }
}

export function voiceUrl(sessionId: string, location: Location = window.location): string {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
  return `${scheme}://${location.host}/api/voice/${sessionId}`
}
