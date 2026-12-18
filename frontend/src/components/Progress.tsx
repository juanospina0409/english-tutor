import { useEffect, useState } from 'react'

import { api } from '../api/client'
import type { ErrorStat, GlossaryEntry, Progress, Scores, SessionReport } from '../types'
import { useConfirm } from './ConfirmDialog'
import { count, ProgressChart, SERIES } from './ProgressChart'

const KIND_LABEL: Record<GlossaryEntry['kind'], string> = {
  vocab: 'Vocabulario',
  correction: 'Forma correcta',
  phrase: 'Frase natural',
  pronunciation: 'Pronunciación',
}

const ERROR_KIND: Record<ErrorStat['kind'], string> = {
  grammar: 'Gramática',
  sound: 'Sonido',
  word: 'Palabra',
}

export function ScoreTiles({ scores }: { scores: Scores }) {
  return (
    <div className="score-tiles">
      {SERIES.map((s) => {
        const value = scores[s.key]
        return (
          <div key={s.key} className="tile">
            <span className="tile-label"><span className="key" style={{ background: s.color }} />{s.label}</span>
            <strong>{value ?? '—'}</strong>
            {value === null ? <small>sin datos</small> : (
              <span className="meter" aria-hidden="true">
                <span style={{ width: `${value}%`, background: s.color }} />
              </span>
            )}
          </div>
        )
      })}
    </div>
  )
}

export function ErrorList({ errors, showSessions = false }: { errors: ErrorStat[]; showSessions?: boolean }) {
  return (
    <ol className="error-list">
      {errors.map((e) => (
        <li key={`${e.kind}:${e.label}`}>
          <span className="tag">{ERROR_KIND[e.kind]}</span> <strong>{e.label}</strong>
          <span className="count"> ×{e.count}{showSessions && e.sessions > 1 ? ` en ${e.sessions} sesiones` : ''}</span>
          <div className="example">{e.example}</div>
        </li>
      ))}
    </ol>
  )
}

export function Glossary({ entries, onListen }: { entries: GlossaryEntry[]; onListen?: (text: string) => void }) {
  return (
    <ul className="glossary">
      {entries.map((g) => (
        <li key={`${g.kind}:${g.term}`}>
          <span className="tag">{KIND_LABEL[g.kind]}</span> <strong>{g.term}</strong>
          {onListen && (
            <button type="button" className="link" aria-label={`Escuchar ${g.term}`}
              onClick={() => onListen(g.term)}>🔊</button>
          )}
          <div className="detail">{g.detail}</div>
          {g.example && <div className="example">{g.example}</div>}
        </li>
      ))}
    </ul>
  )
}

const ESTIMATE_NOTE =
  'Puntuaciones estimadas a partir de tus tarjetas de corrección: sirven para ver tu avance entre sesiones, no son una nota oficial.'

interface ReportProps {
  report: SessionReport
  onClose: () => void
  onListen?: (text: string) => void
}

export function SessionReportView({ report, onClose, onListen }: ReportProps) {
  if (report.turns === 0) {
    return (
      <section className="report">
        <h2>Sesión terminada</h2>
        <p>No dijiste ninguna frase, así que no hay resumen.</p>
        <button type="button" onClick={onClose}>Volver al inicio</button>
      </section>
    )
  }
  return (
    <section className="report">
      <h2>Resumen de la sesión</h2>
      <p className="muted">
        {count(report.turns, 'frase', 'frases')} ({count(report.spoken_turns, 'hablada', 'habladas')}) · {count(report.words, 'palabra', 'palabras')}
      </p>
      <ScoreTiles scores={report.scores} />
      <p className="note">{ESTIMATE_NOTE}</p>
      {report.missing_cards > 0 && (
        <p className="note">{count(report.missing_cards, 'frase quedó', 'frases quedaron')} sin tarjeta y no cuentan en las puntuaciones.</p>
      )}
      <h3>Tus 3 errores principales</h3>
      {report.top_errors.length ? <ErrorList errors={report.top_errors} /> : <p>¡Ningún error repetido! 🎉</p>}
      <h3>Glosario de la sesión</h3>
      {report.glossary.length ? <Glossary entries={report.glossary} onListen={onListen} /> : <p>Nada nuevo esta vez.</p>}
      <button type="button" onClick={onClose}>Volver al inicio</button>
    </section>
  )
}

/** The home screen's progress: chart, recurring errors, memory and the full glossary. */
/** The progress from the server, reloaded after a session is deleted. */
function useProgress() {
  const [progress, setProgress] = useState<Progress | null>(null)
  const [failed, setFailed] = useState(false)
  const [version, setVersion] = useState(0) // bumped after a deletion: reload everything

  useEffect(() => {
    let alive = true
    api.progress()
      .then((p) => alive && setProgress(p))
      .catch(() => alive && setFailed(true))
    return () => {
      alive = false
    }
  }, [version])

  const { confirm, dialog } = useConfirm()
  const remove = async (id: string) => {
    const ok = await confirm({
      title: '¿Borrar esta sesión?',
      message: 'Sale de la gráfica, los errores y el glosario.',
      confirmLabel: 'Borrar',
      danger: true,
    })
    if (!ok) return
    api.discardSession(id)
      .then(() => setVersion((v) => v + 1))
      .catch(() => setFailed(true))
  }
  return { progress, failed, version, remove, dialog }
}

export function ProgressPanel({ onListen }: { onListen?: (text: string) => void }) {
  const { progress, failed, version, remove, dialog } = useProgress()

  if (failed) return <p className="muted">No se pudo cargar tu progreso.</p>
  if (!progress) return null
  if (!progress.sessions.length) {
    return <p className="muted">Termina una sesión con «Terminar» para empezar a ver tu progreso aquí.</p>
  }
  return (
    <section className="progress">
      <h2>Tu progreso</h2>
      {dialog}
      <ProgressChart sessions={progress.sessions} onDelete={remove} />
      <p className="note">{ESTIMATE_NOTE}</p>
      {progress.recurring.length > 0 && (
        <>
          <h3>Errores que se repiten</h3>
          <ErrorList errors={progress.recurring} showSessions />
        </>
      )}
      {progress.notes.length > 0 && (
        <details>
          <summary>Lo que el tutor recuerda de ti</summary>
          <ul>{progress.notes.map((n) => <li key={n}>{n}</li>)}</ul>
        </details>
      )}
      <FullGlossary key={version} onListen={onListen} />
    </section>
  )
}

/** Every session's glossary, loaded the first time it is opened. */
function FullGlossary({ onListen }: { onListen?: (text: string) => void }) {
  const [entries, setEntries] = useState<GlossaryEntry[] | null>(null)
  const load = (open: boolean) => {
    if (open && entries === null) api.glossary().then(setEntries).catch(() => setEntries([]))
  }
  return (
    <details onToggle={(e) => load((e.currentTarget as HTMLDetailsElement).open)}>
      <summary>Glosario completo</summary>
      {entries === null ? <p className="muted">Cargando…</p> : <Glossary entries={entries} onListen={onListen} />}
    </details>
  )
}
