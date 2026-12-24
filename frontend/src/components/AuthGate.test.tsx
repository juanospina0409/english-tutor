import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { UNAUTHORIZED } from '../api/client'
import { AuthGate } from './AuthGate'

const app = <p>practice</p>

describe('AuthGate', () => {
  it('opens straight away when the server has no login', async () => {
    const client = { authStatus: vi.fn().mockResolvedValue({ required: false, ok: true }), login: vi.fn() }
    render(<AuthGate client={client}>{app}</AuthGate>)
    expect(await screen.findByText('practice')).toBeInTheDocument()
  })

  it('keeps retrying while the server does not answer', async () => {
    vi.useFakeTimers()
    const client = {
      authStatus: vi.fn()
        .mockRejectedValueOnce(new Error('502: Bad Gateway'))
        .mockResolvedValue({ required: false, ok: true }),
      login: vi.fn(),
    }
    render(<AuthGate client={client}>{app}</AuthGate>)
    expect(screen.getByRole('status')).toHaveTextContent('Conectando')
    await act(() => vi.advanceTimersByTimeAsync(2100))
    expect(screen.getByText('practice')).toBeInTheDocument()
    vi.useRealTimers()
  })

  it('asks for the key, shows a wrong one and opens with the right one', async () => {
    const login = vi.fn()
      .mockRejectedValueOnce(new Error('401: Wrong token'))
      .mockResolvedValue({ ok: true })
    const client = { authStatus: vi.fn().mockResolvedValue({ required: true, ok: false }), login }
    render(<AuthGate client={client}>{app}</AuthGate>)
    const input = await screen.findByLabelText('Clave de acceso')

    await userEvent.type(input, 'guess')
    await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Clave incorrecta')

    await userEvent.clear(input)
    await userEvent.type(input, 'right')
    await userEvent.click(screen.getByRole('button', { name: 'Entrar' }))
    expect(await screen.findByText('practice')).toBeInTheDocument()
    expect(login).toHaveBeenLastCalledWith('right')
  })

  it('asks again when a request comes back unauthorized', async () => {
    const authStatus = vi.fn()
      .mockResolvedValueOnce({ required: true, ok: true })
      .mockResolvedValue({ required: true, ok: false })
    render(<AuthGate client={{ authStatus, login: vi.fn() }}>{app}</AuthGate>)
    await screen.findByText('practice')
    act(() => { window.dispatchEvent(new Event(UNAUTHORIZED)) })
    expect(await screen.findByLabelText('Clave de acceso')).toBeInTheDocument()
  })
})
