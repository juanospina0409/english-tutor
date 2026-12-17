import { useEffect, useMemo } from 'react'

import { openMic } from '../audio/mic'
import { TutorPlayer } from '../audio/player'
import { useAppDispatch, type AppDispatch } from '../store'
import { connectionChanged, micFailed, tutorSpeakingChanged, voiceReset } from '../store/voiceSlice'
import { VoiceClient } from './client'
import { dispatchServerEvent } from './events'
import { voiceUrl } from './protocol'

function buildClient(sessionId: string, dispatch: AppDispatch): VoiceClient {
  const client: VoiceClient = new VoiceClient({
    url: voiceUrl(sessionId),
    openMic: async (onFrame) => {
      try {
        const stop = await openMic(onFrame)
        dispatch(micFailed(null))
        return stop
      } catch (error) {
        dispatch(micFailed(`No se pudo abrir el micrófono: ${(error as Error).message}`))
        throw error
      }
    },
    player: new TutorPlayer((speaking) => {
      client.setTutorSpeaking(speaking)
      dispatch(tutorSpeakingChanged(speaking))
    }),
    onEvent: (event) => dispatchServerEvent(dispatch, event),
    onConnection: (connected) => dispatch(connectionChanged(connected)),
  })
  return client
}

/** The voice client of the active session; connected while the session is open. */
export function useVoice(sessionId: string | undefined): VoiceClient | null {
  const dispatch = useAppDispatch()
  const client = useMemo(
    () => (sessionId ? buildClient(sessionId, dispatch) : null),
    [sessionId, dispatch],
  )

  useEffect(() => {
    if (!client) return
    client.connect()
    return () => {
      client.close()
      dispatch(voiceReset())
    }
  }, [client, dispatch])

  return client
}
