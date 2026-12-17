import { useEffect, useRef } from 'react'

const TYPING = new Set(['INPUT', 'TEXTAREA', 'SELECT'])

function isTyping(target: EventTarget | null): boolean {
  return target instanceof HTMLElement && (TYPING.has(target.tagName) || target.isContentEditable)
}

/** Hold the space bar to talk (push-to-talk), except while typing in a field. */
export function useSpaceToTalk(enabled: boolean, onDown: () => void, onUp: () => void): void {
  const handlers = useRef({ onDown, onUp })
  useEffect(() => {
    handlers.current = { onDown, onUp }
  })

  useEffect(() => {
    if (!enabled) return
    let held = false
    const down = (event: KeyboardEvent) => {
      if (event.code !== 'Space' || event.repeat || held || isTyping(event.target)) return
      event.preventDefault()
      held = true
      handlers.current.onDown()
    }
    const up = (event: KeyboardEvent) => {
      if (event.code !== 'Space' || !held) return
      event.preventDefault()
      held = false
      handlers.current.onUp()
    }
    window.addEventListener('keydown', down)
    window.addEventListener('keyup', up)
    return () => {
      window.removeEventListener('keydown', down)
      window.removeEventListener('keyup', up)
      if (held) handlers.current.onUp()
    }
  }, [enabled])
}
