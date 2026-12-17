import { act, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { StartupGate } from './StartupGate'

describe('StartupGate', () => {
  it('shows the loading screen until the voice models are ready, then the app', async () => {
    vi.useFakeTimers()
    const poll = vi.fn()
      .mockRejectedValueOnce(new Error('502: Bad Gateway')) // backend still starting
      .mockResolvedValueOnce({ speech: false })
      .mockResolvedValue({ speech: true })
    render(<StartupGate poll={poll}><p>practice</p></StartupGate>)
    expect(screen.getByRole('status')).toHaveTextContent('Cargando los modelos de voz')
    await act(() => vi.advanceTimersByTimeAsync(2100))
    expect(screen.queryByText('practice')).toBeNull()
    await act(() => vi.advanceTimersByTimeAsync(2100))
    expect(screen.getByText('practice')).toBeInTheDocument()
    expect(poll).toHaveBeenCalledTimes(3)
    vi.useRealTimers()
  })
})
