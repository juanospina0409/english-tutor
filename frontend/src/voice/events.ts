import type { AppDispatch } from '../store'
import { feedbackReceived, turnFailed, tutorFinished, tutorOpening, tutorReplied, userSaid } from '../store/practiceSlice'
import { partialCleared, partialHeard, userSpeakingChanged } from '../store/voiceSlice'
import type { ServerEvent } from './protocol'

export const NOTHING_HEARD = 'No te escuché bien. Intenta de nuevo.'

/** Maps what the voice server says onto the store. */
export function dispatchServerEvent(dispatch: AppDispatch, event: ServerEvent): void {
  switch (event.type) {
    case 'vad':
      dispatch(userSpeakingChanged(event.speaking))
      break
    case 'opening':
      dispatch(tutorOpening())
      break
    case 'partial':
      dispatch(partialHeard(event.text))
      break
    case 'final':
      dispatch(partialCleared())
      dispatch(userSaid({ text: event.text, seq: event.seq }))
      break
    case 'feedback':
      dispatch(feedbackReceived({ seq: event.seq, card: event.card, partial: event.partial }))
      break
    case 'empty':
      dispatch(partialCleared())
      dispatch(turnFailed(NOTHING_HEARD))
      break
    case 'reply':
      dispatch(tutorReplied({ text: event.text, provider: event.provider, isLocal: event.is_local }))
      break
    case 'audio_end':
      // interrupted: the learner already spoke or typed over the tutor ("thinking" again)
      if (!event.interrupted) dispatch(tutorFinished())
      break
    case 'error':
      dispatch(partialCleared())
      dispatch(turnFailed(event.detail))
      break
    default:
      break // mode needs no state change
  }
}
