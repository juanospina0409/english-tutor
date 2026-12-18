import { act, fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { ConfirmDialog, useConfirm } from './ConfirmDialog'

const OPTIONS = { title: '¿Apagar English Tutor?', message: 'Se detiene el tutor.', confirmLabel: 'Apagar' }

describe('ConfirmDialog', () => {
  it('is a modal dialog that focuses Cancelar and answers with its buttons', () => {
    const onClose = vi.fn()
    render(<ConfirmDialog {...OPTIONS} danger onClose={onClose} />)
    const dialog = screen.getByRole('alertdialog', { name: OPTIONS.title })
    expect(dialog).toHaveAccessibleDescription(OPTIONS.message)
    expect(screen.getByRole('button', { name: 'Cancelar' })).toHaveFocus()
    expect(screen.getByRole('button', { name: 'Apagar' })).toHaveClass('danger')

    fireEvent.click(screen.getByRole('button', { name: 'Apagar' }))
    expect(onClose).toHaveBeenLastCalledWith(true)
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(onClose).toHaveBeenLastCalledWith(false)
  })

  it('cancels with Escape and keeps Tab and the space bar inside', () => {
    const onClose = vi.fn()
    const onWindowKey = vi.fn()
    window.addEventListener('keydown', onWindowKey)
    render(<ConfirmDialog {...OPTIONS} onClose={onClose} />)
    const dialog = screen.getByRole('alertdialog')

    fireEvent.keyDown(dialog, { key: 'Tab' })
    expect(screen.getByRole('button', { name: 'Apagar' })).toHaveFocus()
    fireEvent.keyDown(dialog, { key: 'Tab' })
    expect(screen.getByRole('button', { name: 'Cancelar' })).toHaveFocus()
    fireEvent.keyDown(dialog, { key: ' ', code: 'Space' })
    expect(onWindowKey).not.toHaveBeenCalled()  // no push-to-talk behind the dialog

    fireEvent.keyDown(dialog, { key: 'Escape' })
    expect(onClose).toHaveBeenCalledWith(false)
    window.removeEventListener('keydown', onWindowKey)
  })
})

describe('useConfirm', () => {
  function Harness({ onAnswer }: { onAnswer: (ok: boolean) => void }) {
    const { confirm, dialog } = useConfirm()
    return (
      <>
        <button type="button" onClick={() => confirm(OPTIONS).then(onAnswer)}>Abrir</button>
        {dialog}
      </>
    )
  }

  it('resolves with the answer and closes the dialog', async () => {
    const onAnswer = vi.fn()
    render(<Harness onAnswer={onAnswer} />)
    fireEvent.click(screen.getByRole('button', { name: 'Abrir' }))
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: 'Apagar' }))
    })
    expect(onAnswer).toHaveBeenCalledWith(true)
    expect(screen.queryByRole('alertdialog')).toBeNull()
  })
})
