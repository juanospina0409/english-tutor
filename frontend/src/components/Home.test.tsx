import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { api } from '../api/client'
import type { Profile } from '../types'
import { Home } from './Home'

vi.mock('./Progress', () => ({ ProgressPanel: () => <p>progreso</p> }))

const ANA: Profile = {
  name: 'Ana', occupation: 'Backend developer', goal: 'Remote jobs',
  situations: '', interests: '', struggles: '',
}

function renderHome() {
  return render(<Home starting={false} onStart={vi.fn()} onListen={vi.fn()} onError={vi.fn()} />)
}

describe('Home', () => {
  afterEach(() => vi.restoreAllMocks())

  it('asks the questions before the first session and saves the answers', async () => {
    vi.spyOn(api, 'profile').mockResolvedValue(null)
    const save = vi.spyOn(api, 'saveProfile').mockImplementation(async (p) => p)
    renderHome()
    await screen.findByText(/cuéntale al tutor sobre ti/)
    expect(screen.queryByText('Empezar')).toBeNull()
    const saveButton = screen.getByRole('button', { name: 'Guardar' })
    expect(saveButton).toBeDisabled()

    fireEvent.change(screen.getByLabelText(/Cómo te llamas/), { target: { value: ' Ana ' } })
    fireEvent.change(screen.getByLabelText(/A qué te dedicas/), { target: { value: 'Backend developer' } })
    fireEvent.change(screen.getByLabelText(/Para qué quieres mejorar/), { target: { value: 'Remote jobs' } })
    expect(saveButton).toBeEnabled()
    await act(async () => fireEvent.click(saveButton))

    expect(save).toHaveBeenCalledWith(ANA)
    expect(screen.getByText('Empezar')).toBeInTheDocument()
    expect(screen.getByText('Ana')).toBeInTheDocument()
  })

  it('the compact pop-up leaves the progress out', async () => {
    vi.spyOn(api, 'profile').mockResolvedValue(ANA)
    const { rerender } = render(
      <Home starting={false} onStart={vi.fn()} onListen={vi.fn()} onError={vi.fn()} compact />,
    )
    await screen.findByText('Empezar')
    expect(screen.queryByText('progreso')).toBeNull()
    rerender(<Home starting={false} onStart={vi.fn()} onListen={vi.fn()} onError={vi.fn()} />)
    expect(screen.getByText('progreso')).toBeInTheDocument()
  })

  it('goes straight to the scenarios when the profile exists, and lets you edit it', async () => {
    vi.spyOn(api, 'profile').mockResolvedValue(ANA)
    renderHome()
    await screen.findByText('Empezar')
    fireEvent.click(screen.getByRole('button', { name: 'Editar perfil' }))
    expect(screen.getByLabelText(/A qué te dedicas/)).toHaveValue('Backend developer')
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(screen.getByText('Empezar')).toBeInTheDocument()
  })
})
