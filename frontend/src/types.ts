export type Scenario = 'free' | 'tech_interview' | 'casual' | 'travel' | 'work_meeting' | 'custom'
export type Level = 'A2' | 'B1' | 'B2' | 'C1'

export interface Session {
  id: string
  scenario: Scenario
  custom_topic: string | null
  level: Level
  focus: string | null
  started_at: string
}

export interface Fallback {
  provider: string
  kind: string
  retry_after: number | null
}

export interface TurnResponse {
  reply: string
  provider: string
  is_local: boolean
  fallbacks: Fallback[]
}

export interface ProviderStatus {
  name: string
  is_local: boolean
  cooldown_s: number
}

export interface Translation {
  source: string
  text: string | null // null while it is being translated
}

export interface Sound {
  expected: string // IPA
  heard: string | null // null: the sound was not heard at all
  tip: string
}

export interface PronunciationTip {
  word: string
  ipa: string
  guide: string // respelling for a Spanish reader, stressed syllable in capitals
  heard_as: string | null // what speech recognition understood instead
  sounds: Sound[]
}

export interface GrammarFix {
  wrong: string
  right: string
  why: string // may be empty: the local model does not explain
}

export interface VocabTip {
  word: string
  meaning: string
  example: string
}

/** Mirrors backend app.feedback.card.FeedbackCard. */
export interface FeedbackCard {
  spoken: boolean
  reviewed: boolean // false: no language model could review grammar this time
  grammar: GrammarFix[]
  natural: string | null
  vocabulary: VocabTip[]
  pronunciation: PronunciationTip[]
  pronunciation_checked?: boolean // false: no phoneme analysis, so no pronunciation verdict
}

export type Feedback =
  | { status: 'pending' }
  | { status: 'partial'; card: FeedbackCard } // pronunciation only, grammar still running
  | { status: 'ready'; card: FeedbackCard }
  | { status: 'failed' }

export interface ChatMessage {
  id: number
  role: 'user' | 'assistant'
  text: string
  provider?: string
  isLocal?: boolean
  translation?: Translation
  seq?: number // learner turns: matches the feedback card sent later
  feedback?: Feedback
}

/** Mirrors backend app.conversation.profile.Profile: asked before the first session. */
export interface Profile {
  name: string
  occupation: string
  goal: string
  situations: string
  interests: string
  struggles: string
}

export interface StartSessionInput {
  scenario: Scenario
  custom_topic?: string
  level: Level
  focus?: string // "¿Qué quieres practicar hoy?"
}

export interface TranslateResponse {
  translation: string
  provider: string
}

/** 0-100 estimates; null when the session had nothing to measure them on. */
export interface Scores {
  fluency: number | null
  pronunciation: number | null
  grammar: number | null
  vocabulary: number | null
}

export interface ErrorStat {
  kind: 'grammar' | 'sound' | 'word'
  label: string
  example: string
  count: number
  sessions: number
  last_seen: string | null
}

export interface GlossaryEntry {
  kind: 'vocab' | 'correction' | 'phrase' | 'pronunciation'
  term: string
  detail: string
  example: string
}

/** Mirrors backend app.progress.report.SessionReport. */
export interface SessionReport {
  turns: number
  spoken_turns: number
  words: number
  scores: Scores
  top_errors: ErrorStat[]
  glossary: GlossaryEntry[]
  missing_cards: number
}

export interface SessionPoint {
  id: string
  scenario: Scenario
  custom_topic: string | null
  level: Level
  started_at: string
  turns: number
  scores: Scores
}

export interface Progress {
  sessions: SessionPoint[]
  recurring: ErrorStat[]
  notes: string[]
}

/** Mirrors backend app.api.keys.KeysOut: never the keys, only where each comes from. */
export type KeyProvider = 'gemini' | 'groq'
export interface KeyState {
  source: 'app' | 'env' | null
  hint: string | null // last 4 characters, e.g. "…abcd"
}
export interface ApiKeys {
  providers: Record<KeyProvider, KeyState>
  required: boolean // no local model and no key: the tutor cannot answer yet
}
