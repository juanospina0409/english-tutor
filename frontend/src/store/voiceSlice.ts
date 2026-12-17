import { createSlice, type PayloadAction } from '@reduxjs/toolkit'

import type { VoiceMode } from '../voice/protocol'

export interface VoiceState {
  connected: boolean
  mode: VoiceMode
  handsFree: boolean // hands-free microphone switched on
  recording: boolean // push-to-talk held down
  userSpeaking: boolean
  partial: string
  tutorSpeaking: boolean
  micError: string | null
}

export const initialVoice: VoiceState = {
  connected: false,
  mode: 'ptt',
  handsFree: false,
  recording: false,
  userSpeaking: false,
  partial: '',
  tutorSpeaking: false,
  micError: null,
}

const voiceSlice = createSlice({
  name: 'voice',
  initialState: initialVoice,
  reducers: {
    voiceReset: () => initialVoice,
    connectionChanged: (state, { payload }: PayloadAction<boolean>) => {
      state.connected = payload
    },
    modeChanged: (state, { payload }: PayloadAction<VoiceMode>) => {
      state.mode = payload
      state.handsFree = false
      state.recording = false
    },
    handsFreeChanged: (state, { payload }: PayloadAction<boolean>) => {
      state.handsFree = payload
    },
    recordingChanged: (state, { payload }: PayloadAction<boolean>) => {
      state.recording = payload
    },
    userSpeakingChanged: (state, { payload }: PayloadAction<boolean>) => {
      state.userSpeaking = payload
    },
    partialHeard: (state, { payload }: PayloadAction<string>) => {
      state.partial = payload
    },
    partialCleared: (state) => {
      state.partial = ''
      state.userSpeaking = false
    },
    tutorSpeakingChanged: (state, { payload }: PayloadAction<boolean>) => {
      state.tutorSpeaking = payload
    },
    micFailed: (state, { payload }: PayloadAction<string | null>) => {
      state.micError = payload
      state.handsFree = false
      state.recording = false
    },
  },
})

export const {
  voiceReset,
  connectionChanged,
  modeChanged,
  handsFreeChanged,
  recordingChanged,
  userSpeakingChanged,
  partialHeard,
  partialCleared,
  tutorSpeakingChanged,
  micFailed,
} = voiceSlice.actions
export default voiceSlice.reducer
