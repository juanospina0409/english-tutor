import { useState, type FormEvent } from 'react'

interface Props {
  disabled: boolean
  onSend: (text: string) => void
}

/** Text input for phase 1; phase 2 adds push-to-talk and hands-free voice. */
export function MessageInput({ disabled, onSend }: Props) {
  const [text, setText] = useState('')

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const value = text.trim()
    if (!value) return
    onSend(value)
    setText('')
  }

  return (
    <form className="composer" onSubmit={submit}>
      <input
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Write in English…"
        maxLength={2000}
        disabled={disabled}
        aria-label="Mensaje"
      />
      <button type="submit" disabled={disabled || !text.trim()}>Enviar</button>
    </form>
  )
}
