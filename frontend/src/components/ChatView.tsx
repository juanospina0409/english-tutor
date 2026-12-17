import { Fragment, useEffect, useRef } from 'react'

import type { ChatMessage } from '../types'
import { FeedbackCard, type Listen } from './FeedbackCard'

interface Props {
  messages: ChatMessage[]
  thinking: boolean
  onTranslate?: (id: number, source: string) => void
  onListen?: Listen
}

/** The text selected inside this bubble, if any; otherwise the whole message. */
function phraseToTranslate(bubble: HTMLElement, fullText: string): string {
  const selection = window.getSelection()
  const selected = selection?.toString().trim() ?? ''
  if (selected && selection?.anchorNode && bubble.contains(selection.anchorNode)) return selected
  return fullText
}

function Bubble({ message, onTranslate }: { message: ChatMessage; onTranslate?: Props['onTranslate'] }) {
  const ref = useRef<HTMLDivElement>(null)
  const { translation } = message
  const translate = () => {
    if (ref.current) onTranslate?.(message.id, phraseToTranslate(ref.current, message.text))
  }
  return (
    <div ref={ref} className={`bubble ${message.role}`}>
      <p>{message.text}</p>
      <div className="bubble-meta">
        {message.provider && <small>{message.isLocal ? '💻' : '☁️'} {message.provider}</small>}
        {message.role === 'assistant' && onTranslate && (
          // onMouseDown preventDefault keeps the text selection alive when clicking.
          <button type="button" className="link" onMouseDown={(e) => e.preventDefault()}
            onClick={translate} title="Selecciona una frase para traducir solo esa parte">
            Traducir
          </button>
        )}
      </div>
      {translation && (
        <p className="translation" lang="es">
          {translation.source !== message.text && <q>{translation.source}</q>}{' '}
          {translation.text ?? 'Traduciendo…'}
        </p>
      )}
    </div>
  )
}

export function ChatView({ messages, thinking, onTranslate, onListen }: Props) {
  const end = useRef<HTMLDivElement>(null)
  // Block body on purpose: newer browsers return a Promise from scrollIntoView, and an effect
  // must return nothing or a cleanup function, or React unmounts the whole tree.
  useEffect(() => {
    end.current?.scrollIntoView?.({ behavior: 'smooth' })
  }, [messages, thinking])

  return (
    <div className="chat" aria-live="polite">
      {messages.map((m) => (
        <Fragment key={m.id}>
          <Bubble message={m} onTranslate={onTranslate} />
          {m.feedback && <FeedbackCard feedback={m.feedback} onListen={onListen} />}
        </Fragment>
      ))}
      {thinking && <div className="bubble assistant thinking">…</div>}
      <div ref={end} />
    </div>
  )
}
