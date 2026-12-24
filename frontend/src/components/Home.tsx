import { useEffect, useState } from 'react'

import { api } from '../api/client'
import { useKeys } from '../hooks/useKeys'
import type { Profile, StartSessionInput } from '../types'
import { KeysForm } from './KeysForm'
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
 *  and is offered the AI keys step before they can start; afterwards both are editable.
 *  A server that cannot answer without a key (cloud, no local model) asks for it first. */
export function Home({ starting, onStart, onListen, onError, compact = false }: Props) {
  const { profile, editing, setEditing, saving, save } = useProfile(onError)
  const keys = useKeys(onError)

  if (profile === undefined || keys.keys === undefined) return <p className="form-hint">Cargando…</p>

  const askProfile = profile === null || editing
  // Required or opened: before the profile. Offered: once the profile is answered.
  if (keys.keys && (keys.required || keys.editing || (keys.offer && !askProfile))) {
    return (
      <div className="home">
        <KeysForm keys={keys.keys} onChange={keys.changed}
          onDone={keys.required ? undefined : keys.finish} />
      </div>
    )
  }

  if (askProfile) {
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
        <span className="summary-links">
          <button type="button" className="link" onClick={() => setEditing(true)}>Editar perfil</button>
          <button type="button" className="link" onClick={() => keys.setEditing(true)}>Claves de IA</button>
        </span>
      </div>
      <ScenarioPicker busy={starting} onStart={onStart} />
      {!compact && <ProgressPanel onListen={onListen} />}
    </div>
  )
}
