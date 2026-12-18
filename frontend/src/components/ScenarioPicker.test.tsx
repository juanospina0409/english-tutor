import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { ScenarioPicker } from './ScenarioPicker'

describe('ScenarioPicker', () => {
  it('sends what the learner wants to practise today, trimmed', () => {
    const onStart = vi.fn()
    render(<ScenarioPicker busy={false} onStart={onStart} />)
    fireEvent.change(screen.getByLabelText(/practicar hoy/), { target: { value: ' el pasado simple ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Empezar' }))
    expect(onStart).toHaveBeenCalledWith({ scenario: 'free', level: 'B1', focus: 'el pasado simple' })
  })

  it('leaves the focus out when it is empty', () => {
    const onStart = vi.fn()
    render(<ScenarioPicker busy={false} onStart={onStart} />)
    fireEvent.click(screen.getByRole('button', { name: 'Empezar' }))
    expect(onStart).toHaveBeenCalledWith({ scenario: 'free', level: 'B1' })
  })
})
