import { useEffect, useState } from 'react'

import { api } from '../api/client'
import type { Profile, StartSessionInput } from '../types'
import { ProfileForm } from './ProfileForm'
import { ProgressPanel } from './Progress'
import { ScenarioPicker } from './ScenarioPicker'

interface Props {
  starting: boolean
  onStart: (input: StartSessionInput) => void
  onListen: (text: string) => void
  onError: (message: string) => void
  compact?: boolean // desktop pop-up: no progress, only what is needed to start
}

/** The learner's profile: undefined while it loads, null until they answer the questions. */
function useProfile(onError: (message: string) => void) {
  const [profile, setProfile] = useState<Profile | null | undefined>(undefined)
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    api.profile()
      .then(setProfile)
      .catch((error: Error) => {
        setProfile(null)
        onError(`No se pudo cargar tu perfil: ${error.message}`)
      })
  }, [onError])

  const save = (answers: Profile) => {
    setSaving(true)
    api.saveProfile(answers)
      .then((saved) => {
        setProfile(saved)
        setEditing(false)
      })
      .catch((error: Error) => onError(`No se pudo guardar tu perfil: ${error.message}`))
      .finally(() => setSaving(false))
  }

  return { profile, editing, setEditing, saving, save }
}

/** Start screen. The first time, the learner answers a few questions about themselves
 *  before they can start; afterwards they can edit them. */
export function Home({ starting, onStart, onListen, onError, compact = false }: Props) {
  const { profile, editing, setEditing, saving, save } = useProfile(onError)

  if (profile === undefined) return <p className="form-hint">Cargando…</p>

  if (profile === null || editing) {
    return (
      <div className="home">
        <ProfileForm initial={profile} busy={saving} onSave={save}
          onCancel={profile ? () => setEditing(false) : undefined} />
      </div>
    )
  }

  return (
    <div className="home">
      <div className="profile-summary">
        <span>Hola, <strong>{profile.name}</strong>. El tutor empezará la conversación con algo sobre ti.</span>
        <button type="button" className="link" onClick={() => setEditing(true)}>Editar perfil</button>
      </div>
      <ScenarioPicker busy={starting} onStart={onStart} />
      {!compact && <ProgressPanel onListen={onListen} />}
    </div>
  )
}
