import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { TitleBar } from './TitleBar'

describe('TitleBar', () => {
  it('is a drag region with buttons to change the view and hide', () => {
    const onToggleCompact = vi.fn()
    const onHide = vi.fn()
    const onShutdown = vi.fn()
    const { container, rerender } = render(
      <TitleBar compact onToggleCompact={onToggleCompact} onHide={onHide}
        onShutdown={onShutdown} badge={null} />,
    )
    expect(container.querySelector('[data-tauri-drag-region]')).not.toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Vista completa' }))
    fireEvent.click(screen.getByRole('button', { name: 'Ocultar' }))
    expect(onToggleCompact).toHaveBeenCalledOnce()
    expect(onHide).toHaveBeenCalledOnce()
    fireEvent.click(screen.getByRole('button', { name: 'Apagar' }))
    expect(onShutdown).toHaveBeenCalledOnce()

    rerender(<TitleBar compact={false} onToggleCompact={onToggleCompact} onHide={onHide}
        onShutdown={onShutdown} badge={null} />)
    expect(screen.getByRole('button', { name: 'Vista compacta' })).toBeInTheDocument()
  })
})
