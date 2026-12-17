import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { FeedbackCard as Card } from '../types'
import { FeedbackCard } from './FeedbackCard'

const EMPTY: Card = {
  spoken: true, reviewed: true, grammar: [], natural: null, vocabulary: [], pronunciation: [],
}

const FULL: Card = {
  ...EMPTY,
  grammar: [{ wrong: 'I go', right: 'I went', why: 'Con yesterday va en pasado.' }],
  natural: 'I went home yesterday.',
  vocabulary: [{ word: 'head home', meaning: 'irse a casa', example: 'I headed home.' }],
  pronunciation: [{
    word: 'thought', ipa: 'θˈɔːt', guide: 'THOOT', heard_as: 'taught',
    sounds: [{ expected: 'θ', heard: 't', tip: 'Lengua entre los dientes.' }],
  }],
}

describe('FeedbackCard', () => {
  it('waits quietly while the card is being prepared', () => {
    render(<FeedbackCard feedback={{ status: 'pending' }} />)
    expect(screen.getByText('Revisando…')).toBeTruthy()
  })

  it('shows the pronunciation preview while grammar is still being checked', () => {
    const preview: Card = { ...EMPTY, reviewed: false, pronunciation: FULL.pronunciation }
    render(<FeedbackCard feedback={{ status: 'partial', card: preview }} />)
    expect(screen.getByText('THOOT')).toBeTruthy()
    expect(screen.getByText('Revisando gramática…')).toBeTruthy()
    expect(screen.queryByText(/ningún modelo/)).toBeNull()
  })

  it('shows every section with the correction, the guide and the sound tip', () => {
    render(<FeedbackCard feedback={{ status: 'ready', card: FULL }} />)
    expect(screen.getByText('Correcciones (4)')).toBeTruthy()
    expect(screen.getByText('I go').tagName).toBe('DEL')
    expect(screen.getByText('I went').tagName).toBe('INS')
    expect(screen.getByText('Con yesterday va en pasado.')).toBeTruthy()
    expect(screen.getByText('THOOT')).toBeTruthy()
    expect(screen.getByText('Se entendió «taught».')).toBeTruthy()
    expect(screen.getByText(/Lengua entre los dientes/)).toBeTruthy()
    expect(screen.getByText('irse a casa', { exact: false })).toBeTruthy()
  })

  it('plays a word at normal and slow speed', () => {
    const listen = vi.fn()
    render(<FeedbackCard feedback={{ status: 'ready', card: FULL }} onListen={listen} />)
    fireEvent.click(screen.getByLabelText('Escuchar «thought»'))
    fireEvent.click(screen.getByLabelText('Escuchar «thought» despacio'))
    expect(listen.mock.calls).toEqual([['thought', 1], ['thought', 0.7]])
  })

  it('praises a correct sentence and says when grammar could not be reviewed', () => {
    const { rerender } = render(<FeedbackCard feedback={{ status: 'ready', card: EMPTY }} />)
    expect(screen.getByText('✅ ¡Bien dicho!')).toBeTruthy()
    rerender(<FeedbackCard feedback={{ status: 'ready', card: { ...EMPTY, reviewed: false } }} />)
    expect(screen.getByText(/ningún modelo estaba disponible/)).toBeTruthy()
  })
})
