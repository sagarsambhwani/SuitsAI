import { useEffect, useRef, useState } from 'react'
import {
  Activity,
  ArrowRight,
  BarChart3,
  BookOpen,
  Check,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Columns2,
  Download,
  FileDown,
  Files,
  FileSearch,
  FolderOpen,
  History,
  Layers,
  Menu,
  Monitor,
  Play,
  ScanText,
  ShieldCheck,
  Upload,
  X,
} from 'lucide-react'
import { type Run, type Side, ordered, model, summary, download, importRun, topic, names } from './data'
import { Badge, Evidence } from './components/Evidence'

const stages = [Files, ScanText, FileSearch, Columns2, ShieldCheck]
const panels = {
  runs: 'Saved analyses',
  docs: 'Source documents',
  models: 'Model comparison',
  help: 'About this workspace',
  stage: 'Pipeline inspector',
  import: 'Open local report',
}
type Panel = keyof typeof panels
const nav = [
  ['runs', History, 'Saved analyses'],
  ['docs', FolderOpen, 'Documents'],
  ['models', BarChart3, 'Model comparison'],
] as const

export default function App({ runs }: { runs: Run[] }) {
  const [r, setRun] = useState(runs.find((x) => x.id === 'local-2') || runs[0])
  const [local, setLocal] = useState<Run>()
  const [panel, show] = useState<Panel>()
  const [menu, setMenu] = useState(false)
  const [filter, setFilter] = useState('all')
  const [active, pick] = useState(0)
  const [stage, inspect] = useState(0)
  const [step, setStep] = useState(5)
  const [doc, setDoc] = useState<{ side: Side; page: number }>({ side: 'rule', page: 1 })
  const [error, setError] = useState('')
  const dialog = useRef<HTMLDialogElement>(null)
  const list = ordered(r),
    d = r.review,
    items = summary(r)
  const isLocal = r.id === 'imported',
    playing = step < 5
  const filtered = list
    .map((f, i) => ({ f, i }))
    .filter(({ f }) => filter === 'all' || f.status === filter)
  const current = filtered.find((x) => x.i === active) || filtered[0]
  const held = list.filter((f) => f.status === 'review').length
  const available = local ? [local, ...runs] : runs

  const issues =
    d.rule.invalid.length +
    d.policy.invalid.length +
    d.uncovered.length +
    d.comparisons.filter((x) => !x.count).length
  useEffect(() => {
    if (panel) dialog.current?.showModal()
    else dialog.current?.close()
  }, [panel])
  useEffect(() => {
    if (!playing) return
    const timer = setInterval(() => setStep((k) => Math.min(5, k + 1)), 600)
    return () => clearInterval(timer)
  }, [playing])
  function choose(next: Run) {
    setRun(next)
    show(undefined)
    pick(0)
    setFilter('all')
    setStep(5)
    setMenu(false)
    setDoc({ side: 'rule', page: 1 })
    window.scrollTo(0, 0)
  }
  function open(p: Panel) {
    setMenu(false)
    setError('')
    show(p)
  }
  function source(side: Side, page: number) {
    setDoc({ side, page })
    open('docs')
  }
  function inspectStage(i: number) {
    inspect(i)
    open('stage')
  }
  async function read(file?: File) {
    if (!file) return
    try {
      if (file.size > 20_000_000) throw new Error()
      const next = importRun(await file.text(), file.name)
      setLocal(next)
      choose(next)
    } catch {
      setError('Choose a VoyagerAI review.json file under 20 MB. This file could not be opened.')
    }
  }
  const docs = r.pages?.[doc.side]
  const fragments = list.map((f) => f.quotes[doc.side]).filter((q) => q?.page === doc.page)
  const pageNumbers =
    docs?.map((_, i) => i + 1) ||
    [
      ...new Set([
        1,
        ...list.map((f) => f.quotes[doc.side]?.page || 1),
        ...d[doc.side].sites.map((x) => x.action.page),
      ]),
    ].sort((a, b) => a - b)
  return (
    <div className="shell">
      {menu && <button className="scrim" aria-label="Close navigation" onClick={() => setMenu(false)} />}
      <aside className={menu ? 'shown' : ''}>
        <div className="brand">
          <img src="./brain.png" alt="" />
          Voyager<span>AI</span>
        </div>
        <div className="group">Workspace</div>
        <button
          className="nav selected"
          onClick={() => {
            setMenu(false)
            window.scrollTo(0, 0)
          }}
        >
          <Layers />
          Analysis
        </button>
        {nav.map(([p, Icon, label]) => (
          <button className="nav" onClick={() => open(p)} key={p}>
            <Icon />
            {label}
          </button>
        ))}
        <div className="group">Tools</div>
        <button className="nav" onClick={() => inspectStage(0)}>
          <Activity />
          Pipeline inspector
        </button>
        <button className="nav" onClick={() => open('import')}>
          <Upload />
          Open report
        </button>
        <div className="bottom">
          <svg viewBox="0 0 218 122" aria-hidden="true">
            {Array.from({ length: 18 }, (_, i) => (
              <path
                key={i}
                d={
                  'M-5 ' +
                  (36 + i * 4) +
                  ' C 70 ' +
                  (-45 + i * 8) +
                  ' 112 ' +
                  (170 - i * 5) +
                  ' 225 ' +
                  (25 + i * 4)
                }
              />
            ))}
          </svg>
          <div className="worker">
            <Monitor size={18} />
            <div>
              Local worker<small>Not connected</small>
            </div>
          </div>
        </div>
      </aside>
      <div className="workspace">
        <header>
          <div className="crumb">
            <button className="mobile" aria-label="Open navigation" onClick={() => setMenu(true)}>
              <Menu />
            </button>
            <b className="mobile">VoyagerAI</b>
            <span>Workspace</span>
            <ChevronRight size={15} />
            Analysis
          </div>
          <div className="tools">
            <span className="mode">
              <i />
              {isLocal ? 'Local report' : 'Demo workspace'}
            </span>
            <button className="icon" aria-label="About this workspace" onClick={() => open('help')}>
              <CircleHelp size={20} />
            </button>
          </div>
        </header>
        <main>
          <div className="heading">
            <div>
              <button className="title" onClick={() => open('runs')}>
                <h1>{r.title}</h1>
                <ChevronDown size={22} />
              </button>
              <div className="meta">
                <span>{model(r)}</span>
                <i />
                {isLocal
                  ? 'Opened in this browser'
                  : r.sources.length
                    ? 'Public excerpts'
                    : 'Synthetic PDFs'}
                <i />
                {d.rule.pages + d.policy.pages} pages
              </div>
            </div>
            <div className="buttons">
              <button className="secondary" onClick={() => download(r)}>
                <Download />
                Export JSON
              </button>
              <button className="primary" onClick={() => setStep(playing ? 5 : 0)}>
                {playing ? <X /> : <Play fill="currentColor" />}
                {playing ? 'End replay' : 'Replay run'}
              </button>
            </div>
          </div>
          <section className="panel pipeline">
            <div className="line">
              <h2>Analysis pipeline</h2>
              <button className="link" onClick={() => inspectStage(0)}>
                Inspect data
                <ArrowRight size={15} />
              </button>
            </div>
            <div className="sequence">
              {items.map(([title, counter], i) => {
                const Icon = stages[i]
                return (
                  <button
                    key={title}
                    className={'stage ' + (step > i ? 'done' : i === step ? 'running' : 'waiting')}
                    onClick={() => inspectStage(i)}
                  >
                    <span className="tile">
                      <Icon size={21} />
                      {step > i && (
                        <span className="tick">
                          <Check size={11} strokeWidth={3} />
                        </span>
                      )}
                    </span>
                    <span>
                      {title}
                      <small>{counter}</small>
                    </span>
                  </button>
                )
              })}
            </div>
          </section>
          {playing ? (
            <div className="panel replay" role="status">
              <Activity size={42} />
              <h2>Replaying {items[step]?.[0].toLowerCase()}</h2>
              <p>Recorded results · No models are running</p>
              <progress max="5" value={step + 1} />
            </div>
          ) : (
            <>
              {issues > 0 && (
                <button className="alert" onClick={() => inspectStage(4)}>
                  {issues} unresolved coverage checks · Inspect verification <ArrowRight size={15} />
                </button>
              )}
              <div className="reviewHeading">
                <h2>
                  Findings <span>{list.length}</span>
                </h2>
                <span>{held} held for review</span>
              </div>
              <div className="reviewGrid">
                <div className="panel index">
                  <div className="filter">
                    <span>Filter</span>
                    <select
                      aria-label="Filter findings"
                      value={filter}
                      onChange={(e) => {
                        setFilter(e.target.value)
                        pick(0)
                      }}
                    >
                      <option value="all">All findings</option>
                      {Object.entries(names).map(([id, name]) => (
                        <option key={id} value={id}>
                          {name} ({list.filter((f) => f.status === id).length})
                        </option>
                      ))}
                    </select>
                  </div>
                  {filtered.length > 0 && (
                    <select
                      className="smallSelect"
                      value={current.i}
                      aria-label="Select finding"
                      onChange={(e) => pick(Number(e.target.value))}
                    >
                      {filtered.map(({ f, i }) => (
                        <option value={i} key={i}>
                          #{i + 1} · {names[f.status]} · {topic(f)}
                        </option>
                      ))}
                    </select>
                  )}
                  <div className="results" key={filter + r.id}>
                    {filtered.map(({ f, i }) => (
                      <button
                        key={i}
                        aria-pressed={i === current?.i}
                        className={'item ' + (i === current?.i ? 'chosen' : '')}
                        onClick={() => pick(i)}
                      >
                        <span className="line">
                          <Badge f={f} />
                          <small>#{String(i + 1).padStart(2, '0')}</small>
                        </span>
                        <strong>{topic(f)}</strong>
                        <small>
                          Rule p. {f.page}{' '}
                          {f.quotes.policy ? ' · Policy p. ' + f.quotes.policy.page : ''}
                        </small>
                      </button>
                    ))}
                  </div>
                </div>
                <div className="panel">
                  {current ? (
                    <Evidence key={r.id + current.i} r={r} f={current.f} open={source} />
                  ) : (
                    <div className="empty">
                      No matching findings. Check the pipeline for missing evidence.
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
          <footer>
            {isLocal
              ? 'Local file · Stored in memory until you reload.'
              : 'Saved analysis · Replay uses recorded results. No live processing.'}
          </footer>
        </main>
      </div>
      <dialog
        ref={dialog}
        onCancel={() => show(undefined)}
        onClick={(e) => {
          if (e.target === dialog.current) show(undefined)
        }}
        aria-labelledby="modal-title"
      >
        <div className="modal">
          <div className="line">
            <h2 id="modal-title">{panel && panels[panel]}</h2>
            <button className="icon" aria-label="Close" onClick={() => show(undefined)}>
              <X size={19} />
            </button>
          </div>
          {panel === 'runs' && (
            <>
              <p>Choose a saved report or open a local run.</p>
              {available.map((run) => (
                <button key={run.id} className="choice" onClick={() => choose(run)}>
                  <span>
                    {run.title}
                    <small>
                      {model(run)} · {run.review.findings.length} proposals
                    </small>
                  </span>
                  {run.id === r.id ? <Check /> : <ChevronRight />}
                </button>
              ))}
              <button className="secondary" onClick={() => open('import')}>
                <Upload />
                Open local report
              </button>
            </>
          )}
          {panel === 'stage' && (
            <>
              <p>Recorded output for {r.title}. Select a stage to inspect its data.</p>
              <div className="tabs">
                {items.map(([t], i) => (
                  <button key={t} aria-pressed={stage === i} onClick={() => inspect(i)}>
                    {t}
                  </button>
                ))}
              </div>
              <pre>{JSON.stringify(items[stage][2], null, 2)}</pre>
            </>
          )}
          {panel === 'docs' && (
            <>
              <p>
                {docs
                  ? 'Generated test pages · ' + r.title
                  : 'Only cited fragments are available in local JSON reports.'}
              </p>
              <div className="tabs">
                {(['rule', 'policy'] as const).map((side) => (
                  <button key={side} aria-pressed={doc.side === side} onClick={() => source(side, 1)}>
                    {side === 'rule' ? 'Regulation' : 'Bank policy'}
                  </button>
                ))}
              </div>
              <div className="paper">
                <BookOpen />
                <h3>Page {doc.page}</h3>
                {docs ? (
                  <p>{docs[doc.page - 1]}</p>
                ) : fragments.length ? (
                  [...new Set(fragments.map((q) => q?.text))].map((t) => <p key={t}>{t}</p>)
                ) : (
                  <p>No cited passages on this page.</p>
                )}
              </div>
              <div className="tabs">
                {pageNumbers.map((n) => (
                  <button key={n} onClick={() => source(doc.side, n)} aria-pressed={n === doc.page}>
                    Page {n}
                  </button>
                ))}
              </div>
              {r.sources.length > 0 && (
                <a href={r.sources[doc.side === 'rule' ? 0 : 1]} target="_blank" rel="noreferrer">
                  Original source
                </a>
              )}
              <small className="hash">SHA-256 · {d[doc.side].source}</small>
            </>
          )}
          {panel === 'models' && (
            <>
              <p>Saved results for the same test inputs. Counts include held proposals.</p>
              {[...new Set(runs.map((x) => x.title))].map((t) => (
                <section key={t}>
                  <h3>{t}</h3>
                  {runs
                    .filter((x) => x.title === t)
                    .map((x) => (
                      <button key={x.id} className="choice" onClick={() => choose(x)}>
                        <span>
                          {model(x)}
                          <small>
                            {x.review.findings.filter((f) => f.status === 'gap').length} potential gaps ·{' '}
                            {x.review.findings.filter((f) => f.status === 'review').length} held ·{' '}
                            {x.review.findings.length} total
                          </small>
                        </span>
                        <ChevronRight />
                      </button>
                    ))}
                </section>
              ))}
            </>
          )}
          {panel === 'import' && (
            <>
              <p>
                Select the review.json generated by the local two-PDF pipeline. It stays in this browser
                tab and disappears on reload. Opening another file replaces the last import.
              </p>
              <label className="picker">
                <FileDown />
                Choose review.json
                <input
                  type="file"
                  accept=".json"
                  onChange={(e) => {
                    read(e.target.files?.[0])
                    e.target.value = ''
                  }}
                />
              </label>
              {error && <p role="alert">{error}</p>}
            </>
          )}
          {panel === 'help' && (
            <>
              <p>
                This preview shows nine saved reports across four test scenarios. The examples use
                fictional PDFs or short public excerpts. They are not assessments of any bank.
              </p>
              <p>
                Replay walks through recorded stage outputs in three seconds. The laptop worker and cloud
                queue are not connected yet.
              </p>
              <p>
                Findings are model proposals. Rejected citations and conflicting readings stay visible.
                Confirm scope and applicability before acting.
              </p>
              <button className="secondary" onClick={() => open('import')}>
                <Upload />
                Open local report
              </button>
            </>
          )}
        </div>
      </dialog>
    </div>
  )
}
