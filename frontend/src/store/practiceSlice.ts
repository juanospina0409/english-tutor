import {
  type ActionReducerMapBuilder,
  createAsyncThunk,
  createSlice,
  type PayloadAction,
} from '@reduxjs/toolkit'

import { api } from '../api/client'
import type {
  ChatMessage,
  FeedbackCard,
  Session,
  SessionReport,
  StartSessionInput,
} from '../types'

export interface ActiveProvider {
  name: string
  isLocal: boolean
}

export interface PracticeState {
  session: Session | null
  messages: ChatMessage[]
  status: 'idle' | 'starting' | 'thinking' | 'ending'
  error: string | null
  provider: ActiveProvider | null
  nextId: number
  report: SessionReport | null // shown after "Terminar" until the learner goes back
}

export const initialState: PracticeState = {
  session: null,
  messages: [],
  status: 'idle',
  error: null,
  provider: null,
  nextId: 1,
  report: null,
}

export interface TutorReply {
  text: string
  provider: string
  isLocal: boolean
}

export const startSession = createAsyncThunk('practice/start', (input: StartSessionInput) =>
  api.startSession(input),
)

/** "Terminar": the server waits for the pending cards, then scores the session. */
export const finishSession = createAsyncThunk('practice/finish', (sessionId: string) =>
  api.endSession(sessionId),
)

/** "Descartar": the session is deleted and leaves no trace in the progress. */
export const discardSession = createAsyncThunk('practice/discard', (sessionId: string) =>
  api.discardSession(sessionId),
)

/** Spanish translation on demand: of the selected phrase, or of the whole message. */
export const translateMessage = createAsyncThunk(
  'practice/translate',
  async ({ source }: { id: number; source: string }) => (await api.translate(source)).translation,
)

/** "Terminar" (with a report) and "Descartar" (without a trace). */
function addClosingCases(builder: ActionReducerMapBuilder<PracticeState>) {
  const closing = (state: PracticeState) => {
    state.status = 'ending'
    state.error = null
  }
  const failed = (what: string) => (state: PracticeState, { error }: { error: { message?: string } }) => {
    state.status = 'idle'
    state.error = `No se pudo ${what} la sesión: ${error.message ?? 'error'}`
  }
  builder
    .addCase(finishSession.pending, closing)
    .addCase(finishSession.fulfilled, (state, { payload }) => {
      Object.assign(state, initialState, { report: payload })
    })
    .addCase(finishSession.rejected, failed('cerrar'))
    .addCase(discardSession.pending, closing)
    .addCase(discardSession.fulfilled, () => initialState)
    .addCase(discardSession.rejected, failed('descartar'))
}

const findMessage = (state: PracticeState, id: number) => state.messages.find((m) => m.id === id)

const practiceSlice = createSlice({
  name: 'practice',
  initialState,
  reducers: {
    endSession: () => initialState,
    reportClosed: () => initialState,
    tutorOpening: (state) => {
      state.status = 'thinking'
      state.error = null
    },
    /** The tutor stopped talking. Normally its reply already ended "thinking"; an opening
     *  that had nothing to say ends here. */
    tutorFinished: (state) => {
      if (state.status === 'thinking') state.status = 'idle'
    },
    textSent: (state) => {
      state.status = 'thinking'
      state.error = null
    },
    userSaid: (state, { payload }: PayloadAction<{ text: string; seq: number }>) => {
      state.status = 'thinking'
      state.error = null
      state.messages.push({
        id: state.nextId++,
        role: 'user',
        text: payload.text,
        seq: payload.seq,
        feedback: { status: 'pending' },
      })
    },
    feedbackReceived: (
      state,
      {
        payload,
      }: PayloadAction<{ seq: number; card: FeedbackCard | null; partial?: boolean }>,
    ) => {
      const message = state.messages.find((m) => m.role === 'user' && m.seq === payload.seq)
      if (!message) return
      if (payload.partial) {
        // a preview never replaces the full card (a restarted review can preview again)
        if (payload.card && message.feedback?.status !== 'ready') {
          message.feedback = { status: 'partial', card: payload.card }
        }
        return
      }
      message.feedback = payload.card ? { status: 'ready', card: payload.card } : { status: 'failed' }
    },
    tutorReplied: (state, { payload }: PayloadAction<TutorReply>) => {
      state.status = 'idle'
      state.provider = { name: payload.provider, isLocal: payload.isLocal }
      state.messages.push({ id: state.nextId++, role: 'assistant', ...payload })
    },
    errorShown: (state, { payload }: PayloadAction<string>) => {
      state.error = payload
    },
    turnFailed: (state, { payload }: PayloadAction<string>) => {
      state.status = 'idle'
      state.error = payload
      // No reply means no card will come for the last thing the learner said.
      const last = state.messages.at(-1)
      if (last?.role === 'user' && last.feedback?.status === 'pending') delete last.feedback
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(startSession.pending, (state) => {
        state.status = 'starting'
        state.error = null
      })
      .addCase(startSession.fulfilled, (state, { payload }) => {
        Object.assign(state, initialState, { session: payload })
      })
      .addCase(startSession.rejected, (state, { error }) => {
        state.status = 'idle'
        state.error = error.message ?? 'No se pudo iniciar la sesión'
      })
    addClosingCases(builder)
    builder
      .addCase(translateMessage.pending, (state, { meta }) => {
        const message = findMessage(state, meta.arg.id)
        if (message) message.translation = { source: meta.arg.source, text: null }
      })
      .addCase(translateMessage.fulfilled, (state, { meta, payload }) => {
        const message = findMessage(state, meta.arg.id)
        if (message) message.translation = { source: meta.arg.source, text: payload }
      })
      .addCase(translateMessage.rejected, (state, { meta, error }) => {
        const message = findMessage(state, meta.arg.id)
        if (message) delete message.translation
        state.error = `No se pudo traducir: ${error.message ?? 'error'}`
      })
  },
})

export const {
  endSession,
  reportClosed,
  textSent,
  tutorOpening,
  tutorFinished,
  userSaid,
  tutorReplied,
  turnFailed,
  feedbackReceived,
  errorShown,
} = practiceSlice.actions
export default practiceSlice.reducer
