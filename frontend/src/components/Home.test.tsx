import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { api } from '../api/client'
import { KEYS_STEP_DONE } from '../hooks/useKeys'
import type { ApiKeys, Profile } from '../types'
import { Home } from './Home'

vi.mock('./Progress', () => ({ ProgressPanel: () => <p>progreso</p> }))

const ANA: Profile = {
  name: 'Ana', occupation: 'Backend developer', goal: 'Remote jobs',
  situations: '', interests: '', struggles: '',
}

const keyState = (gemini: ApiKeys['providers']['gemini'], required = false): ApiKeys => ({
  providers: { gemini, groq: { source: null, hint: null } }, required,
})
const NO_KEYS = keyState({ source: null, hint: null })
const ENV_KEY = keyState({ source: 'env', hint: '…1234' })
const NEED_KEY = keyState({ source: null, hint: null }, true)

function renderHome() {
  return render(<Home starting={false} onStart={vi.fn()} onListen={vi.fn()} onError={vi.fn()} />)
}

describe('Home', () => {
  beforeEach(() => { vi.spyOn(api, 'keys').mockResolvedValue(ENV_KEY) })
  afterEach(() => {
    vi.restoreAllMocks()
    localStorage.clear()
  })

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

  it('a server without a key asks for one before anything, with no way around it', async () => {
    vi.spyOn(api, 'profile').mockResolvedValue(ANA)
    vi.spyOn(api, 'keys').mockResolvedValue(NEED_KEY)
    const save = vi.spyOn(api, 'saveKey').mockResolvedValue(keyState({ source: 'app', hint: '…5678' }))
    renderHome()
    await screen.findByText('Conecta el tutor con una IA')
    expect(screen.queryByText('Empezar')).toBeNull()
    expect(screen.queryByRole('button', { name: /Omitir/ })).toBeNull()

    fireEvent.change(screen.getAllByPlaceholderText('Pega tu clave')[0], { target: { value: 'AIza-key-5678' } })
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Guardar Gemini' })))
    expect(save).toHaveBeenCalledWith('gemini', 'AIza-key-5678')
    expect(screen.getByText('Guardada en la app (…5678)')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Listo' }))
    expect(screen.getByText('Empezar')).toBeInTheDocument()
    expect(localStorage.getItem(KEYS_STEP_DONE)).toBe('1')
  })

  it('offers the keys once after the profile while none is set, and remembers a skip', async () => {
    vi.spyOn(api, 'profile').mockResolvedValue(ANA)
    vi.spyOn(api, 'keys').mockResolvedValue(NO_KEYS)
    const { unmount } = renderHome()
    await screen.findByText('Claves de IA (opcional)')
    fireEvent.click(screen.getByRole('button', { name: 'Omitir por ahora' }))
    expect(screen.getByText('Empezar')).toBeInTheDocument()

    unmount()
    renderHome()
    expect(await screen.findByText('Empezar')).toBeInTheDocument()
    expect(screen.queryByText('Claves de IA (opcional)')).toBeNull()
  })

  it('the profile comes before the optional keys step', async () => {
    vi.spyOn(api, 'profile').mockResolvedValue(null)
    vi.spyOn(api, 'keys').mockResolvedValue(NO_KEYS)
    renderHome()
    await screen.findByText(/cuéntale al tutor sobre ti/)
    expect(screen.queryByText('Claves de IA (opcional)')).toBeNull()
  })

  it('the keys can be reviewed later from the start screen', async () => {
    vi.spyOn(api, 'profile').mockResolvedValue(ANA)
    renderHome()
    await screen.findByText('Empezar')
    fireEvent.click(screen.getByRole('button', { name: 'Claves de IA' }))
    expect(screen.getByText('Configurada en el .env del servidor (…1234)')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Listo' }))
    expect(screen.getByText('Empezar')).toBeInTheDocument()
  })
})
