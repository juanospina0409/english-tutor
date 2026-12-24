import { useCallback, type ReactNode } from 'react'

import { ANDROID_START, isAndroidApp } from './android'
import { ChatView } from './components/ChatView'
import { useConfirm } from './components/ConfirmDialog'
import { Home } from './components/Home'
import { TitleBar } from './components/TitleBar'
import { useDesktop } from './desktop/useDesktop'
import { MessageInput } from './components/MessageInput'
import { ModeBadge } from './components/ModeBadge'
import { PlaybackControls } from './components/PlaybackControls'
import { SCENARIOS } from './components/ScenarioPicker'
import { ThemeToggle } from './components/ThemeToggle'
import { UpdateBanner } from './components/UpdateBanner'
import { VoiceBar } from './components/VoiceBar'
import { useProviderStatus } from './hooks/useProviderStatus'
import { useTheme } from './hooks/useTheme'
import { useAppDispatch, useAppSelector } from './store'
import { api } from './api/client'
import {
  discardSession,
  errorShown,
  finishSession,
  reportClosed,
  startSession,
  textSent,
  translateMessage,
} from './store/practiceSlice'
import { SessionReportView } from './components/Progress'
import type { VoiceClient } from './voice/client'
import { useVoice } from './voice/useVoice'
import type { Theme } from './theme'

function SessionHeader() {
  const dispatch = useAppDispatch()
  const session = useAppSelector((s) => s.practice.session)!
  const ending = useAppSelector((s) => s.practice.status === 'ending')
  const label = SCENARIOS.find((s) => s.value === session.scenario)?.label
  const { confirm, dialog } = useConfirm()
  const discard = async () => {
    const ok = await confirm({
      title: '¿Descartar esta sesión?',
      message: 'Se borra todo lo que dijiste en ella y no cuenta en tu progreso.',
      confirmLabel: 'Descartar',
      danger: true,
    })
    if (ok) dispatch(discardSession(session.id))
  }
  return (
    <div className="session-header">
      {dialog}
      <span>{session.custom_topic ?? label} · {session.level}</span>
      <span className="session-actions">
        <button type="button" className="secondary" disabled={ending}
          title="Borra esta sesión: no cuenta en tu progreso ni en la memoria"
          onClick={discard}>
          Descartar
        </button>
        <button type="button" disabled={ending} onClick={() => dispatch(finishSession(session.id))}>
          {ending ? 'Un momento…' : 'Terminar'}
        </button>
      </span>
    </div>
  )
}

/** Outside a session there is no voice connection: play the word directly. */
function useListen() {
  const dispatch = useAppDispatch()
  return (text: string) => {
    api.speak(text, 1)
      .then((wav) => {
        const url = URL.createObjectURL(wav)
        const audio = new Audio(url)
        audio.onended = () => URL.revokeObjectURL(url)
        return audio.play()
      })
      .catch((error: Error) => dispatch(errorShown(`No se pudo reproducir: ${error.message}`)))
  }
}

function Practice({ client }: { client: VoiceClient }) {
  const dispatch = useAppDispatch()
  const { messages, status } = useAppSelector((s) => s.practice)
  const connected = useAppSelector((s) => s.voice.connected)
  const sendText = (text: string) => {
    dispatch(textSent())
    client.sendText(text)
  }
  const listen = (text: string, speed: number) => {
    api.speak(text, speed)
      .then((wav) => client.sayPhrase(wav))
      .catch((error: Error) => dispatch(errorShown(`No se pudo reproducir: ${error.message}`)))
  }
  return (
    <>
      <SessionHeader />
      <ChatView messages={messages} thinking={status === 'thinking'}
        onTranslate={(id, source) => dispatch(translateMessage({ id, source }))}
        onListen={listen} />
      <PlaybackControls client={client} />
      <VoiceBar client={client} />
      <MessageInput disabled={!connected || status !== 'idle'} onSend={sendText} />
    </>
  )
}

/** In a browser: the title, the provider badge and the theme toggle. */
function BrowserHeader({ badge, theme, onToggleTheme }: { badge: ReactNode; theme: Theme; onToggleTheme: () => void }) {
  return (
    <header>
      <h1>English Tutor</h1>
      <span className="header-actions">
        {badge}
        {isAndroidApp() && (
          <a className="header-link" href={ANDROID_START} title="Conectar la app con otro servidor">
            Servidor
          </a>
        )}
        <ThemeToggle theme={theme} onToggle={onToggleTheme} />
      </span>
    </header>
  )
}

export default function App() {
  const dispatch = useAppDispatch()
  const { session, status, error, provider, report } = useAppSelector((s) => s.practice)
  const micError = useAppSelector((s) => s.voice.micError)
  const providers = useProviderStatus()
  const client = useVoice(session?.id)
  const listen = useListen()
  const showError = useCallback((message: string) => dispatch(errorShown(message)), [dispatch])
  const { confirm, dialog } = useConfirm()
  const { desktop, compact, toggleCompact, hide, shutdown, update, updating, install } =
    useDesktop(showError, confirm)
  const { theme, toggleTheme } = useTheme()
  const badge = <ModeBadge provider={provider} status={providers} />

  let screen
  if (report) {
    screen = <SessionReportView report={report} onListen={listen} onClose={() => dispatch(reportClosed())} />
  } else if (session && client) {
    screen = <Practice client={client} />
  } else {
    screen = (
      <Home starting={status === 'starting'} onStart={(i) => dispatch(startSession(i))}
        onListen={listen} onError={showError} compact={compact} />
    )
  }

  return (
    <main className={`app${desktop ? ' desktop' : ''}${compact ? ' compact' : ''}`}>
      {desktop ? (
        <TitleBar compact={compact} onToggleCompact={toggleCompact} onHide={hide}
          onShutdown={shutdown} theme={theme} onToggleTheme={toggleTheme} badge={badge} />
      ) : (
        <BrowserHeader badge={badge} theme={theme} onToggleTheme={toggleTheme} />
      )}
      {update && <UpdateBanner update={update} updating={updating} onInstall={install} />}
      {screen}
      {dialog}
      {(error || micError) && <p className="error" role="alert">{error ?? micError}</p>}
    </main>
  )
}
