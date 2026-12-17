import type { Feedback, FeedbackCard as Card, GrammarFix, PronunciationTip, VocabTip } from '../types'

export type Listen = (text: string, speed: number) => void

const SLOW = 0.7

function ListenButtons({ text, onListen }: { text: string; onListen?: Listen }) {
  if (!onListen) return null
  return (
    <span className="listen">
      <button type="button" className="link" onClick={() => onListen(text, 1)}
        aria-label={`Escuchar «${text}»`}>🔊</button>
      <button type="button" className="link" onClick={() => onListen(text, SLOW)}
        aria-label={`Escuchar «${text}» despacio`}>🐢</button>
    </span>
  )
}

function Pronunciation({ tip, onListen }: { tip: PronunciationTip; onListen?: Listen }) {
  return (
    <li>
      <strong>{tip.word}</strong> <span className="guide">{tip.guide}</span>{' '}
      <span className="ipa">/{tip.ipa}/</span> <ListenButtons text={tip.word} onListen={onListen} />
      {tip.heard_as && <div className="heard-as">Se entendió «{tip.heard_as}».</div>}
      <ul className="sounds">
        {tip.sounds.map((s) => (
          <li key={s.expected}>
            <span className="ipa">/{s.expected}/</span>
            {s.heard ? <> sonó como <span className="ipa">/{s.heard}/</span></> : ' no se oyó'}
            : {s.tip}
          </li>
        ))}
      </ul>
    </li>
  )
}

function Grammar({ fix }: { fix: GrammarFix }) {
  return (
    <li>
      <del>{fix.wrong}</del> → <ins>{fix.right}</ins>
      {fix.why && <div className="why">{fix.why}</div>}
    </li>
  )
}

function Vocabulary({ tip, onListen }: { tip: VocabTip; onListen?: Listen }) {
  return (
    <li>
      <strong>{tip.word}</strong> <ListenButtons text={tip.word} onListen={onListen} />: {tip.meaning}
      <div className="example">«{tip.example}»</div>
    </li>
  )
}

function countOf(card: Card): number {
  return card.pronunciation.length + card.grammar.length + card.vocabulary.length + (card.natural ? 1 : 0)
}

function Sections({ card, onListen }: { card: Card; onListen?: Listen }) {
  return (
    <>
      {card.pronunciation.length > 0 && (
        <section><h4>🗣️ Pronunciación</h4><ul>
          {card.pronunciation.map((t) => <Pronunciation key={t.word} tip={t} onListen={onListen} />)}
        </ul></section>
      )}
      {card.grammar.length > 0 && (
        <section><h4>✏️ Gramática</h4><ul>
          {card.grammar.map((f) => <Grammar key={`${f.wrong}>${f.right}`} fix={f} />)}
        </ul></section>
      )}
      {card.natural && (
        <section><h4>💬 Más natural</h4>
          <p lang="en">«{card.natural}» <ListenButtons text={card.natural} onListen={onListen} /></p>
        </section>
      )}
      {card.vocabulary.length > 0 && (
        <section><h4>📚 Vocabulario</h4><ul>
          {card.vocabulary.map((v) => <Vocabulary key={v.word} tip={v} onListen={onListen} />)}
        </ul></section>
      )}
    </>
  )
}

/** The corrections of one learner turn. It arrives after the tutor's reply and never
 *  interrupts it; it starts open and can be folded away. */
export function FeedbackCard({ feedback, onListen }: { feedback: Feedback; onListen?: Listen }) {
  if (feedback.status === 'pending') return <p className="feedback pending">Revisando…</p>
  if (feedback.status === 'failed') {
    return <p className="feedback pending">No pude preparar las correcciones de esta frase.</p>
  }
  const { card } = feedback
  if (feedback.status === 'partial') {
    return (
      <details className="feedback" open>
        <summary>Pronunciación</summary>
        <Sections card={card} onListen={onListen} />
        <p className="note pending">Revisando gramática…</p>
      </details>
    )
  }
  const total = countOf(card)
  return (
    <details className="feedback" open>
      <summary>{total ? `Correcciones (${total})` : '✅ ¡Bien dicho!'}</summary>
      <Sections card={card} onListen={onListen} />
      {!card.reviewed && (
        <p className="note">La gramática no se revisó: ningún modelo estaba disponible.</p>
      )}
      {total === 0 && card.reviewed && <p className="note">Sin correcciones para esta frase.</p>}
    </details>
  )
}
