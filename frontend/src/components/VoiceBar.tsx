import { useAppDispatch, useAppSelector } from '../store'
import { handsFreeChanged, modeChanged, recordingChanged } from '../store/voiceSlice'
import type { VoiceClient } from '../voice/client'
import type { VoiceMode } from '../voice/protocol'
import { useSpaceToTalk } from '../voice/useSpaceToTalk'

const MODES: { value: VoiceMode; label: string }[] = [
  { value: 'ptt', label: 'Pulsar para hablar' },
  { value: 'handsfree', label: 'Manos libres' },
]

/** A phone or tablet: no space bar to mention. */
const TOUCH = typeof window !== 'undefined' && window.matchMedia?.('(pointer: coarse)').matches === true

function useStatusText(): string {
  const voice = useAppSelector((s) => s.voice)
  const thinking = useAppSelector((s) => s.practice.status === 'thinking')
  if (!voice.connected) return 'Conectando…'
  if (voice.tutorSpeaking) return 'El tutor está hablando…'
  if (thinking) return 'Pensando…'
  if (voice.recording || voice.userSpeaking) return 'Te escucho…'
  if (voice.mode === 'handsfree') return voice.handsFree ? 'Escuchando: habla cuando quieras' : 'Micrófono en pausa'
  return TOUCH ? 'Mantén pulsado el botón para hablar' : 'Mantén pulsado el botón o la barra espaciadora para hablar'
}

/** Voice actions that keep the client and the store in step. */
function useVoiceActions(client: VoiceClient) {
  const dispatch = useAppDispatch()
  return {
    press: async () => {
      dispatch(recordingChanged(true))
      await client.pttDown().catch(() => {})
      if (!client.recording) dispatch(recordingChanged(false))
    },
    release: () => {
      client.pttUp()
      dispatch(recordingChanged(false))
    },
    toggleHandsFree: async (on: boolean) => {
      await client.setHandsFree(on).catch(() => {})
      dispatch(handsFreeChanged(client.handsFree))
    },
    changeMode: (mode: VoiceMode) => {
      client.setMode(mode)
      dispatch(modeChanged(mode))
    },
  }
}

function ModeSwitch({ mode, onChange }: { mode: VoiceMode; onChange: (m: VoiceMode) => void }) {
  return (
    <div className="segmented" role="radiogroup" aria-label="Modo de voz">
      {MODES.map((m) => (
        <button key={m.value} type="button" role="radio" aria-checked={mode === m.value}
          className={mode === m.value ? 'active' : ''} onClick={() => onChange(m.value)}>
          {m.label}
        </button>
      ))}
    </div>
  )
}

/** The release then reaches the button even if the layout moves under the pointer. */
function capturePointer(button: HTMLButtonElement, pointerId: number): void {
  try {
    button.setPointerCapture(pointerId)
  } catch {
    // No active pointer (synthetic events): recording still starts, just without capture.
  }
}

function MicButton({ actions }: { actions: ReturnType<typeof useVoiceActions> }) {
  const { mode, handsFree, recording, connected } = useAppSelector((s) => s.voice)
  if (mode === 'handsfree') {
    return (
      <button type="button" className={`mic ${handsFree ? 'on' : ''}`} disabled={!connected}
        onClick={() => actions.toggleHandsFree(!handsFree)}>
        {handsFree ? '⏸️ Pausar micrófono' : '🎙️ Activar micrófono'}
      </button>
    )
  }
  return (
    <button type="button" className={`mic ${recording ? 'on' : ''}`} disabled={!connected}
      onPointerDown={(e) => {
        capturePointer(e.currentTarget, e.pointerId)
        void actions.press()
      }}
      onPointerUp={actions.release} onPointerCancel={actions.release}
      onContextMenu={(e) => e.preventDefault()}>
      {recording ? '🎙️ Suelta para enviar' : '🎙️ Mantén pulsado para hablar'}
    </button>
  )
}

export function VoiceBar({ client }: { client: VoiceClient }) {
  const { mode, partial, connected } = useAppSelector((s) => s.voice)
  const actions = useVoiceActions(client)
  const status = useStatusText()
  useSpaceToTalk(mode === 'ptt' && connected, actions.press, actions.release)

  return (
    <section className="voice-bar" aria-label="Voz">
      <ModeSwitch mode={mode} onChange={actions.changeMode} />
      <MicButton actions={actions} />
      <output className="voice-status">{status}</output>
      {/* Always rendered (fixed height) so the live transcript never shifts the layout. */}
      <p className="partial" aria-live="polite">{partial && `«${partial}…»`}</p>
    </section>
  )
}
