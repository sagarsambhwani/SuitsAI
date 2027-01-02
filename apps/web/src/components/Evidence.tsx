import { useState } from 'react'
import {
  ArrowUpRight,
  BookOpen,
  Check,
  Copy,
  FileText,
  PenLine,
  ShieldAlert,
  TriangleAlert,
} from 'lucide-react'
import { type Finding, type Side, type Run, names, topic } from '../data'

export function Badge({ f }: { f: Finding }) {
  const Icon = f.status === 'aligned' ? Check : f.status === 'gap' ? TriangleAlert : ShieldAlert
  return (
    <span className={'badge ' + f.status}>
      <Icon size={14} />
      {names[f.status]}
    </span>
  )
}

function highlight(text: string, other?: string) {
  if (!other || text === other) return text
  const terms = other.toLowerCase().split(/\s+/)
  return text
    .split(/(\b\d+(?:\.\d+)?\s+(?:(?:business|working|calendar) )?(?:days?|hours?|months?|years?)\b)/gi)
    .map((s, i) => (i % 2 && !terms.includes(s.split(' ')[0]) ? <mark key={i}>{s}</mark> : s))
}

export function Evidence({ r, f, open }: { r: Run; f: Finding; open: (s: Side, page: number) => void }) {
  const [copy, setCopy] = useState('Copy')
  const held = f.status === 'review' || f.flags.length > 0
  const draft = f.status === 'gap' && !held ? f.draft : ''
  async function copyDraft() {
    try {
      await navigator.clipboard.writeText(draft)
      setCopy('Copied')
    } catch {
      setCopy('Select text to copy')
    }
    setTimeout(() => setCopy('Copy'), 2000)
  }
  return (
    <article className="detail">
      <div className="line">
        <h2>{topic(f)}</h2>
        <Badge f={f} />
      </div>
      <div className="quotes">
        {(['rule', 'policy'] as const).map((side) => {
          const q = f.quotes[side],
            Icon = side === 'rule' ? BookOpen : FileText
          return (
            <div key={side} className={'quote ' + side}>
              <div className="line">
                <strong>
                  <Icon size={17} />
                  {side === 'rule' ? 'Regulation' : 'Bank policy'}
                </strong>
                {q && (
                  <button className="ref" onClick={() => open(side, q.page)}>
                    p. {q.page}
                    <ArrowUpRight size={14} />
                  </button>
                )}
              </div>
              <blockquote>
                {q
                  ? highlight(q.text, f.quotes[side === 'rule' ? 'policy' : 'rule']?.text)
                  : 'No unique source quote was verified.'}
              </blockquote>
            </div>
          )
        })}
      </div>
      {held && (
        <div className="warning">
          <b>Withheld from the report</b>
          <ul>
            {f.flags.map((x, i) => (
              <li key={i}>{x}</li>
            ))}
          </ul>
        </div>
      )}
      <h3>Model rationale</h3>
      <p>{f.reason || 'No explanation returned.'}</p>
      {draft && (
        <div className="draft">
          <div className="line">
            <strong>
              <PenLine size={16} />
              Suggested revision
            </strong>
            <button onClick={copyDraft}>
              {copy === 'Copied' ? <Check size={15} /> : <Copy size={15} />}
              {copy}
            </button>
          </div>
          <p>{draft}</p>
        </div>
      )}
      <div className="note">
        <ShieldAlert size={15} />
        Human review required before any policy change.
      </div>
    </article>
  )
}
