import { useAppSelector } from '../store'
import type { VoiceClient } from '../voice/client'

/** Replay the tutor's last reply at normal or slow speed, or stop it. */
export function PlaybackControls({ client }: { client: VoiceClient }) {
  const speaking = useAppSelector((s) => s.voice.tutorSpeaking)
  const hasReply = useAppSelector((s) => s.practice.messages.some((m) => m.role === 'assistant'))

  return (
    <div className="playback" aria-label="Reproducción">
      <button type="button" disabled={!hasReply} onClick={() => client.replay(1)}>
        🔁 Repetir
      </button>
      <button type="button" disabled={!hasReply} onClick={() => client.replay(0.75)}>
        🐢 Repetir a 0.75x
      </button>
      <button
        type="button"
        disabled={!speaking}
        onClick={() => client.stopTutor()}
        title="Corta al tutor para que puedas hablar ya. Pulsar para hablar también lo corta."
      >
        ✋ Interrumpir
      </button>
    </div>
  )
}
