import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { SessionPoint, SessionReport } from '../types'
import { SessionReportView } from './Progress'
import { ProgressChart } from './ProgressChart'

const REPORT: SessionReport = {
  turns: 5, spoken_turns: 4, words: 48, missing_cards: 1,
  scores: { fluency: 72, pronunciation: 64, grammar: 80, vocabulary: null },
  top_errors: [{
    kind: 'grammar', label: 'go → went', example: 'Yesterday I go → Yesterday I went',
    count: 2, sessions: 1, last_seen: null,
  }],
  glossary: [{ kind: 'vocab', term: 'stock up on', detail: 'abastecerse de', example: 'We stocked up.' }],
}

const point = (id: string, day: number, scores: SessionPoint['scores']): SessionPoint => ({
  id, scenario: 'free', custom_topic: null, level: 'B1',
  started_at: `2026-12-${String(day).padStart(2, '0')}T10:00:00Z`, turns: 6, scores,
})

describe('SessionReportView', () => {
  it('shows the four scores, the top errors and the glossary', () => {
    const listen = vi.fn()
    const close = vi.fn()
    render(<SessionReportView report={REPORT} onListen={listen} onClose={close} />)
    expect(screen.getByText('72')).toBeTruthy()
    expect(screen.getByText('sin datos')).toBeTruthy() // vocabulary had too few words
    expect(screen.getByText('go → went')).toBeTruthy()
    expect(screen.getByText(/1 frase quedó sin tarjeta/)).toBeTruthy()
    fireEvent.click(screen.getByLabelText('Escuchar stock up on'))
    expect(listen).toHaveBeenCalledWith('stock up on')
    fireEvent.click(screen.getByText('Volver al inicio'))
    expect(close).toHaveBeenCalled()
  })

  it('an empty session just says so', () => {
    render(<SessionReportView report={{ ...REPORT, turns: 0 }} onClose={() => {}} />)
    expect(screen.getByText(/No dijiste ninguna frase/)).toBeTruthy()
  })
})

describe('ProgressChart', () => {
  const sessions = [
    point('a', 1, { fluency: 50, pronunciation: 40, grammar: 60, vocabulary: null }),
    point('b', 2, { fluency: 55, pronunciation: null, grammar: 62, vocabulary: 45 }),
    point('c', 3, { fluency: 61, pronunciation: 52, grammar: 70, vocabulary: 50 }),
  ]

  it('labels each line at its last value and breaks lines on missing scores', () => {
    const { container } = render(<ProgressChart sessions={sessions} />)
    expect(screen.getByText('Fluidez 61')).toBeTruthy()
    expect(screen.getByText('Gramática 70')).toBeTruthy()
    const orange = container.querySelectorAll('path[stroke="#f47230"]')
    expect(orange).toHaveLength(2) // pronunciation is missing in the second session
  })

  it('has a table view with every value', () => {
    render(<ProgressChart sessions={sessions} />)
    const rows = screen.getAllByRole('row')
    expect(rows).toHaveLength(4)
    expect(rows[2].textContent).toContain('—')
  })

  it('each row of the table can delete its session', () => {
    const remove = vi.fn()
    render(<ProgressChart sessions={sessions} onDelete={remove} />)
    fireEvent.click(screen.getAllByRole('button', { name: /Borrar la sesión/ })[1])
    expect(remove).toHaveBeenCalledWith('b')
  })

  it('shows a tooltip for the session under the pointer', () => {
    const { container } = render(<ProgressChart sessions={sessions} />)
    fireEvent.mouseEnter(container.querySelectorAll('rect.hit')[2])
    expect(screen.getByRole('status').textContent).toContain('Vocabulario: 50')
  })
})
