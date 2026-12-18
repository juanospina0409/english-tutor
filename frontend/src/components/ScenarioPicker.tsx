import { useState, type FormEvent } from 'react'

import type { Level, Scenario, StartSessionInput } from '../types'

export const SCENARIOS: { value: Scenario; label: string }[] = [
  { value: 'free', label: 'Conversación libre' },
  { value: 'tech_interview', label: 'Entrevista técnica (desarrollo de software)' },
  { value: 'casual', label: 'Charla casual' },
  { value: 'travel', label: 'Viajes' },
  { value: 'work_meeting', label: 'Reunión de trabajo' },
  { value: 'custom', label: 'Tema personalizado' },
]
const LEVELS: Level[] = ['A2', 'B1', 'B2', 'C1']

/** What the learner wants to practise in this session: the tutor opens with it. */
function FocusField({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <label>
      ¿Qué quieres practicar hoy? (opcional)
      <textarea rows={2} value={value} onChange={(e) => onChange(e.target.value)} maxLength={300}
        placeholder="Ej.: hablar de mi último proyecto, usar el pasado, presentarme en una entrevista" />
    </label>
  )
}

interface Props {
  busy: boolean
  onStart: (input: StartSessionInput) => void
}

export function ScenarioPicker({ busy, onStart }: Props) {
  const [scenario, setScenario] = useState<Scenario>('free')
  const [level, setLevel] = useState<Level>('B1')
  const [topic, setTopic] = useState('')
  const [focus, setFocus] = useState('')
  const needsTopic = scenario === 'custom' && !topic.trim()

  const submit = (event: FormEvent) => {
    event.preventDefault()
    onStart({
      scenario, level,
      ...(scenario === 'custom' ? { custom_topic: topic.trim() } : {}),
      ...(focus.trim() ? { focus: focus.trim() } : {}),
    })
  }

  return (
    <form className="picker" onSubmit={submit}>
      <label>
        Escenario
        <select value={scenario} onChange={(e) => setScenario(e.target.value as Scenario)}>
          {SCENARIOS.map((s) => <option key={s.value} value={s.value}>{s.label}</option>)}
        </select>
      </label>
      {scenario === 'custom' && (
        <label>
          Tema
          <input value={topic} onChange={(e) => setTopic(e.target.value)} maxLength={300} />
        </label>
      )}
      <label>
        Nivel
        <select value={level} onChange={(e) => setLevel(e.target.value as Level)}>
          {LEVELS.map((l) => <option key={l}>{l}</option>)}
        </select>
      </label>
      <FocusField value={focus} onChange={setFocus} />
      <button type="submit" disabled={busy || needsTopic}>Empezar</button>
    </form>
  )
}
