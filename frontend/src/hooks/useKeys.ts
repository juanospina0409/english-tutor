import { useCallback, useEffect, useState } from 'react'

import { api } from '../api/client'
import type { ApiKeys } from '../types'
import { KEYS_CHANGED } from './useProviderStatus'

/** Set once the learner saved a key or skipped the step on this device. */
export const KEYS_STEP_DONE = 'tutor.keysStepDone'

/** The AI keys step. Blocking when the server has no tutor without a key (a cloud server on
 *  its first run); otherwise offered once, after the profile, while no key is set at all. */
export function useKeys(onError: (message: string) => void) {
  // undefined while it loads, null if it could not be read (the step is then left out)
  const [keys, setKeys] = useState<ApiKeys | null | undefined>(undefined)
  const [editing, setEditing] = useState(false)
  const [stepDone, setStepDone] = useState(() => localStorage.getItem(KEYS_STEP_DONE) === '1')

  useEffect(() => {
    api.keys()
      .then(setKeys)
      .catch((error: Error) => {
        setKeys(null)
        onError(`No se pudieron cargar las claves de IA: ${error.message}`)
      })
  }, [onError])

  const changed = useCallback((next: ApiKeys) => {
    setKeys(next)
    setEditing(true) // stays open after a save, to add the other key, until "Listo"
    window.dispatchEvent(new Event(KEYS_CHANGED))
  }, [])

  const finish = useCallback(() => {
    localStorage.setItem(KEYS_STEP_DONE, '1')
    setStepDone(true)
    setEditing(false)
  }, [])

  const anyKey = !!keys && Object.values(keys.providers).some((p) => p.source !== null)
  return {
    keys,
    required: keys?.required ?? false,
    offer: !!keys && !anyKey && !stepDone,
    editing,
    setEditing,
    changed,
    finish,
  }
}
