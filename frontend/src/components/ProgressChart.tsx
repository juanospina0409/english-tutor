import { useState } from 'react'

import type { Scores, SessionPoint } from '../types'

/** The four scores in a fixed order; each keeps its colour (reference palette slots 1-4). */
export const SERIES: { key: keyof Scores; label: string; color: string }[] = [
  { key: 'fluency', label: 'Fluidez', color: '#257de0' },
  { key: 'pronunciation', label: 'Pronunciación', color: '#f47230' },
  { key: 'grammar', label: 'Gramática', color: '#00b894' },
  { key: 'vocabulary', label: 'Vocabulario', color: '#f2a600' },
]

const W = 640
const H = 220
const PAD = { top: 12, right: 120, bottom: 28, left: 34 }
const PLOT_W = W - PAD.left - PAD.right
const PLOT_H = H - PAD.top - PAD.bottom
const TICKS = [0, 25, 50, 75, 100]
const LABEL_GAP = 13 // minimum vertical distance between end labels

export const shortDate = (iso: string) =>
  new Date(iso).toLocaleDateString('es', { day: 'numeric', month: 'short' })

const y = (value: number) => PAD.top + PLOT_H * (1 - value / 100)

/** Runs of consecutive sessions with a value: a missing score breaks the line. */
function segments(points: (number | null)[], x: (i: number) => number): string[] {
  const paths: string[] = []
  let current: string[] = []
  points.forEach((value, i) => {
    if (value === null) {
      if (current.length) paths.push(current.join(' '))
      current = []
      return
    }
    current.push(`${current.length ? 'L' : 'M'}${x(i).toFixed(1)},${y(value).toFixed(1)}`)
  })
  if (current.length) paths.push(current.join(' '))
  return paths
}

interface EndLabel {
  label: string
  color: string
  value: number
  x: number
  y: number // where the line ends
  labelY: number // where the text sits after moving apart from the others
}

/** One label per line at its last value, spread apart so they never overlap. */
function endLabels(sessions: SessionPoint[], x: (i: number) => number): EndLabel[] {
  const labels: EndLabel[] = []
  for (const s of SERIES) {
    let last = sessions.length - 1
    while (last >= 0 && sessions[last].scores[s.key] === null) last--
    if (last < 0) continue
    const value = sessions[last].scores[s.key]!
    labels.push({ label: s.label, color: s.color, value, x: x(last), y: y(value), labelY: y(value) })
  }
  labels.sort((a, b) => a.y - b.y)
  for (let i = 1; i < labels.length; i++) {
    labels[i].labelY = Math.max(labels[i].labelY, labels[i - 1].labelY + LABEL_GAP)
  }
  const overflow = labels.length ? labels.at(-1)!.labelY - (H - PAD.bottom) : 0
  if (overflow > 0) labels.forEach((l) => (l.labelY -= overflow))
  return labels
}

const fmt = (v: number | null) => (v === null ? '—' : String(v))

/** "1 frase", "3 frases". */
export const count = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

type X = (i: number) => number

function Axes({ sessions, x }: { sessions: SessionPoint[]; x: X }) {
  const every = Math.ceil(sessions.length / 6) // at most ~6 dates on the axis
  return (
    <>
      {TICKS.map((t) => (
        <g key={t}>
          <line className="grid" x1={PAD.left} x2={PAD.left + PLOT_W} y1={y(t)} y2={y(t)} />
          <text className="tick" x={PAD.left - 6} y={y(t)} dy="0.32em" textAnchor="end">{t}</text>
        </g>
      ))}
      {sessions.map((s, i) => i % every === 0 && (
        <text key={s.id} className="tick" x={x(i)} y={H - 8} textAnchor="middle">
          {shortDate(s.started_at)}
        </text>
      ))}
    </>
  )
}

function Lines({ sessions, x, hover }: { sessions: SessionPoint[]; x: X; hover: number | null }) {
  return SERIES.map((s) => {
    const values = sessions.map((p) => p.scores[s.key])
    return (
      <g key={s.key}>
        {segments(values, x).map((d) => (
          <path key={d} d={d} fill="none" stroke={s.color} strokeWidth={2}
            strokeLinejoin="round" strokeLinecap="round" />
        ))}
        {values.map((v, i) => v !== null && (
          <circle key={sessions[i].id} cx={x(i)} cy={y(v)} r={hover === i ? 5 : 4}
            fill={s.color} strokeWidth={2} style={{ stroke: 'var(--surface)' }} />
        ))}
      </g>
    )
  })
}

function EndLabels({ labels }: { labels: EndLabel[] }) {
  return labels.map((l) => (
    <g key={l.label} className="end-label">
      {Math.abs(l.labelY - l.y) > 1 && (
        <line x1={l.x + 6} y1={l.y} x2={l.x + 14} y2={l.labelY} strokeWidth={1} style={{ stroke: 'var(--fg-faint)' }} />
      )}
      <circle cx={l.x + 18} cy={l.labelY} r={3} fill={l.color} />
      <text x={l.x + 25} y={l.labelY} dy="0.32em">{l.label} {l.value}</text>
    </g>
  ))
}

function Tooltip({ session, left }: { session: SessionPoint; left: number }) {
  return (
    <output className="tooltip" style={{ left: `${(left / W) * 100}%` }}>
      <strong>{shortDate(session.started_at)}</strong> · {count(session.turns, 'frase', 'frases')}
      {SERIES.map((s) => (
        <div key={s.key}>
          <span className="key" style={{ background: s.color }} />
          {s.label}: <b>{fmt(session.scores[s.key])}</b>
        </div>
      ))}
    </output>
  )
}

type OnDelete = (id: string) => void

function DataTable({ sessions, onDelete }: { sessions: SessionPoint[]; onDelete?: OnDelete }) {
  return (
    <details className="chart-table">
      <summary>Ver tabla</summary>
      <table>
        <thead>
          <tr>
            <th>Sesión</th>{SERIES.map((s) => <th key={s.key}>{s.label}</th>)}
            {onDelete && <th><span className="sr-only">Borrar</span></th>}
          </tr>
        </thead>
        <tbody>
          {sessions.map((p) => (
            <tr key={p.id}>
              <td>{shortDate(p.started_at)}</td>
              {SERIES.map((s) => <td key={s.key}>{fmt(p.scores[s.key])}</td>)}
              {onDelete && (
                <td>
                  <button type="button" className="link" onClick={() => onDelete(p.id)}
                    aria-label={`Borrar la sesión del ${shortDate(p.started_at)}`}>🗑</button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  )
}

export function ProgressChart({ sessions, onDelete }: { sessions: SessionPoint[]; onDelete?: OnDelete }) {
  const [hover, setHover] = useState<number | null>(null)
  const n = sessions.length
  const step = n > 1 ? PLOT_W / (n - 1) : 0
  const hitWidth = Math.max(step, 24)
  const x = (i: number) => PAD.left + (n > 1 ? i * step : PLOT_W / 2)
  return (
    <figure className="chart">
      <ul className="legend" aria-hidden="true">
        {SERIES.map((s) => (
          <li key={s.key}><span className="key" style={{ background: s.color }} />{s.label}</li>
        ))}
      </ul>
      <div className="chart-plot">
        <svg viewBox={`0 0 ${W} ${H}`} role="img" onMouseLeave={() => setHover(null)}
          aria-label={`Puntuaciones de tus ${n} sesiones; la tabla de abajo tiene los valores`}>
          <Axes sessions={sessions} x={x} />
          {hover !== null && (
            <line className="crosshair" x1={x(hover)} x2={x(hover)} y1={PAD.top} y2={PAD.top + PLOT_H} />
          )}
          <Lines sessions={sessions} x={x} hover={hover} />
          <EndLabels labels={endLabels(sessions, x)} />
          {sessions.map((s, i) => (
            <rect key={s.id} className="hit" x={x(i) - hitWidth / 2} y={PAD.top}
              width={hitWidth} height={PLOT_H} onMouseEnter={() => setHover(i)} />
          ))}
        </svg>
        {hover !== null && <Tooltip session={sessions[hover]} left={x(hover)} />}
      </div>
      <DataTable sessions={sessions} onDelete={onDelete} />
    </figure>
  )
}
