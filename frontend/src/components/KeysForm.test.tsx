import { act, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { api } from '../api/client'
import type { ApiKeys } from '../types'
import { KeysForm } from './KeysForm'

const KEYS: ApiKeys = {
  providers: {
    gemini: { source: 'app', hint: '…5678' },
    groq: { source: 'env', hint: '…abcd' },
  },
  required: false,
}

describe('KeysForm', () => {
  afterEach(() => vi.restoreAllMocks())

  it('shows where each key comes from, never the key', () => {
    render(<KeysForm keys={KEYS} onChange={vi.fn()} onDone={vi.fn()} />)
    expect(screen.getByText('Guardada en la app (…5678)')).toBeInTheDocument()
    expect(screen.getByText('Configurada en el .env del servidor (…abcd)')).toBeInTheDocument()
    for (const input of screen.getAllByPlaceholderText(/clave nueva/)) {
      expect(input).toHaveAttribute('type', 'password')
      expect(input).toHaveValue('')
    }
  })

  it('explains a refused key and keeps what was typed', async () => {
    vi.spyOn(api, 'saveKey').mockRejectedValue(new Error('400: Invalid key'))
    const onChange = vi.fn()
    render(<KeysForm keys={KEYS} onChange={onChange} onDone={vi.fn()} />)
    const [gemini] = screen.getAllByPlaceholderText(/clave nueva/)
    fireEvent.change(gemini, { target: { value: 'AIza-wrong' } })
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Guardar Gemini' })))
    expect(screen.getByRole('alert')).toHaveTextContent('Clave no válida')
    expect(gemini).toHaveValue('AIza-wrong')
    expect(onChange).not.toHaveBeenCalled()
  })

  it('says when the key could not be checked', async () => {
    vi.spyOn(api, 'saveKey').mockRejectedValue(new Error('502: Could not check the key'))
    render(<KeysForm keys={KEYS} onChange={vi.fn()} onDone={vi.fn()} />)
    fireEvent.change(screen.getAllByPlaceholderText(/clave nueva/)[1], { target: { value: 'gsk_12345678' } })
    await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Guardar Groq' })))
    expect(screen.getByRole('alert')).toHaveTextContent('No se pudo comprobar')
  })

  it('only a key saved in the app can be removed from it', async () => {
    const removed: ApiKeys = { ...KEYS, providers: { ...KEYS.providers, gemini: { source: null, hint: null } } }
    const remove = vi.spyOn(api, 'deleteKey').mockResolvedValue(removed)
    const onChange = vi.fn()
    render(<KeysForm keys={KEYS} onChange={onChange} onDone={vi.fn()} />)
    const buttons = screen.getAllByRole('button', { name: 'Quitar' })
    expect(buttons).toHaveLength(1) // the .env key is managed on the server
    await act(async () => fireEvent.click(buttons[0]))
    expect(remove).toHaveBeenCalledWith('gemini')
    expect(onChange).toHaveBeenCalledWith(removed)
  })

  it('a too short key cannot be sent', () => {
    render(<KeysForm keys={KEYS} onChange={vi.fn()} onDone={vi.fn()} />)
    fireEvent.change(screen.getAllByPlaceholderText(/clave nueva/)[0], { target: { value: 'short' } })
    expect(screen.getByRole('button', { name: 'Guardar Gemini' })).toBeDisabled()
  })

  it('inside the Android app the key pages are text, not links that leave the tutor', () => {
    localStorage.setItem('tutor.androidApp', '1')
    render(<KeysForm keys={KEYS} onChange={vi.fn()} onDone={vi.fn()} />)
    expect(screen.queryByRole('link')).toBeNull()
    expect(screen.getByText('aistudio.google.com/apikey')).toBeInTheDocument()
    localStorage.clear()
  })
})
