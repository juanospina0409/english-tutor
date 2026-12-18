import { useState, type FormEvent } from 'react'

import type { Profile } from '../types'

type Field = keyof Profile

/** The questions asked before the first session. The tutor uses the answers to open each
 *  conversation with something about the learner instead of a generic "How are you?". */
export const QUESTIONS: { field: Field; label: string; hint: string; required?: boolean; long?: boolean }[] = [
  { field: 'name', label: '¿Cómo te llamas?', hint: 'Ej.: Ana', required: true },
  {
    field: 'occupation', label: '¿A qué te dedicas?', required: true, long: true,
    hint: 'Trabajo o estudios. Ej.: desarrolladora backend en un banco',
  },
  {
    field: 'goal', label: '¿Para qué quieres mejorar tu inglés?', required: true, long: true,
    hint: 'Ej.: pasar entrevistas para trabajos remotos en EE. UU.',
  },
  {
    field: 'situations', label: '¿En qué situaciones usas o vas a usar el inglés?', long: true,
    hint: 'Ej.: reuniones con clientes, viajes, series sin subtítulos',
  },
  {
    field: 'interests', label: '¿Qué te gusta hacer en tu tiempo libre?', long: true,
    hint: 'Ej.: escalar, leer ciencia ficción, cocinar',
  },
  {
    field: 'struggles', label: '¿Qué es lo que más te cuesta del inglés?', long: true,
    hint: 'Ej.: entender a nativos que hablan rápido, los phrasal verbs',
  },
]

const LIMITS: Record<Field, number> = {
  name: 60, occupation: 300, goal: 400, situations: 400, interests: 400, struggles: 400,
}

function Question({ question: q, value, onChange }: {
  question: (typeof QUESTIONS)[number]
  value: string
  onChange: (value: string) => void
}) {
  const props = {
    value,
    placeholder: q.hint,
    maxLength: LIMITS[q.field],
    onChange: (e: { target: { value: string } }) => onChange(e.target.value),
  }
  return (
    <label>
      {q.label}{q.required && ' *'}
      {q.long ? <textarea rows={2} {...props} /> : <input {...props} />}
    </label>
  )
}

export const EMPTY_PROFILE: Profile = {
  name: '', occupation: '', goal: '', situations: '', interests: '', struggles: '',
}

interface Props {
  initial: Profile | null
  busy: boolean
  onSave: (profile: Profile) => void
  onCancel?: () => void // editing an existing profile
}

export function ProfileForm({ initial, busy, onSave, onCancel }: Props) {
  const [answers, setAnswers] = useState<Profile>(initial ?? EMPTY_PROFILE)
  const missing = QUESTIONS.some((q) => q.required && !answers[q.field].trim())

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const trimmed = Object.fromEntries(
      Object.entries(answers).map(([k, v]) => [k, v.trim()]),
    ) as unknown as Profile
    onSave(trimmed)
  }

  return (
    <form className="picker profile-form" onSubmit={submit}>
      <div>
        <h2>{initial ? 'Tu perfil' : 'Antes de empezar, cuéntale al tutor sobre ti'}</h2>
        <p className="form-hint">
          Con esto el tutor abre cada conversación con preguntas sobre tu vida y tus objetivos.
          Puedes responder en español o en inglés. Las marcadas con * son obligatorias.
        </p>
      </div>
      {QUESTIONS.map((q) => (
        <Question key={q.field} question={q} value={answers[q.field]}
          onChange={(value) => setAnswers((a) => ({ ...a, [q.field]: value }))} />
      ))}
      <div className="form-actions">
        {onCancel && <button type="button" className="secondary" onClick={onCancel}>Cancelar</button>}
        <button type="submit" disabled={busy || missing}>{busy ? 'Guardando…' : 'Guardar'}</button>
      </div>
    </form>
  )
}
