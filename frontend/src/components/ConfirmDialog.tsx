import {
  useCallback, useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode,
} from 'react'

export interface ConfirmOptions {
  title: string
  message: string
  confirmLabel: string
  cancelLabel?: string
  /** Red confirm button, for actions that delete or shut down. */
  danger?: boolean
}

interface Props extends ConfirmOptions {
  onClose: (confirmed: boolean) => void
}

/** Tab and Shift+Tab cycle the dialog's buttons instead of leaving it. */
function cycleFocus(container: HTMLElement, back: boolean) {
  const buttons = [...container.querySelectorAll('button')]
  const index = buttons.indexOf(document.activeElement as HTMLButtonElement)
  buttons[(index + (back ? -1 : 1) + buttons.length) % buttons.length]?.focus()
}

/** The app's own confirmation (instead of window.confirm): its look, and it fits small windows. */
export function ConfirmDialog({ title, message, confirmLabel, cancelLabel = 'Cancelar', danger, onClose }: Props) {
  const id = useId()
  const cancel = useRef<HTMLButtonElement>(null)
  const close = useRef(onClose)
  useEffect(() => {
    close.current = onClose
  })
  // Keys stay in the dialog: Escape cancels, Tab cycles, and the space bar presses a
  // button instead of starting push-to-talk (a window listener).
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    event.stopPropagation()
    if (event.key === 'Escape' || event.key === 'Tab') event.preventDefault()
    if (event.key === 'Escape') close.current(false)
    if (event.key === 'Tab') cycleFocus(event.currentTarget, event.shiftKey)
  }

  // Focus "Cancelar" on open; give the focus back on close.
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    cancel.current?.focus()
    return () => previous?.focus?.()
  }, [])

  return (
    <div className="dialog-backdrop" onMouseDown={(e) => e.target === e.currentTarget && close.current(false)}>
      <div className="dialog" role="alertdialog" aria-modal="true"
        aria-labelledby={`${id}-title`} aria-describedby={`${id}-message`}
        onKeyDown={onKeyDown} onKeyUp={(e) => e.stopPropagation()}>
        <h2 id={`${id}-title`}>{title}</h2>
        <p id={`${id}-message`}>{message}</p>
        <div className="dialog-actions">
          <button ref={cancel} type="button" className="secondary" onClick={() => close.current(false)}>
            {cancelLabel}
          </button>
          <button type="button" className={danger ? 'danger' : undefined} onClick={() => close.current(true)}>
            {confirmLabel}
          </button>
        </div>
      </div>
    </div>
  )
}

type Pending = ConfirmOptions & { resolve: (confirmed: boolean) => void }

/** `await confirm({...})` resolves true or false; render `dialog` where the hook is used. */
export function useConfirm(): { confirm: (options: ConfirmOptions) => Promise<boolean>; dialog: ReactNode } {
  const [pending, setPending] = useState<Pending | null>(null)
  const confirm = useCallback(
    (options: ConfirmOptions) => new Promise<boolean>((resolve) => setPending({ ...options, resolve })),
    [],
  )
  const dialog = pending && (
    <ConfirmDialog {...pending} onClose={(confirmed) => {
      pending.resolve(confirmed)
      setPending(null)
    }} />
  )
  return { confirm, dialog }
}
