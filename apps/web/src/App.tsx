import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity,
  ArrowRight,
  BarChart3,
  BookOpen,
  Check,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Cloud,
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
  RefreshCw,
  ScanText,
  ShieldCheck,
  Trash2,
  Upload,
  X,
} from 'lucide-react'
import { type Run, type Side, ordered, model, summary, download, importRun, topic, names } from './data'
import {
  ACTIVE_STATES,
  ApiError,
  type CloudConnection,
  type CloudJob,
  type WorkerStatus,
  DEFAULT_API_URL,
  clearConnection,
  deleteJob,
  formatStage,
  getJob,
  getReport,
  jobToRun,
  listJobs,
  loadConnection,
  saveConnection,
  submitJob,
  validateApiUrl,
} from './api'
import { Badge, Evidence } from './components/Evidence'

const stages = [Files, ScanText, FileSearch, Columns2, ShieldCheck]
const panels = {
  cloud: 'Live cloud jobs',
  runs: 'Saved analyses',
  docs: 'Source documents',
  models: 'Model comparison',
  help: 'About this workspace',
  stage: 'Pipeline inspector',
  import: 'Open local report',
}
type Panel = keyof typeof panels
const nav = [
  ['cloud', Cloud, 'Live jobs'],
  ['runs', History, 'Demo analyses'],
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

  // Live cloud state (kept strictly separate from demo examples).
  const [conn, setConn] = useState<CloudConnection | null>(() => loadConnection())
  const [apiInput, setApiInput] = useState(() => loadConnection()?.apiUrl || DEFAULT_API_URL)
  const [tokInput, setTokInput] = useState('')
  const [cloudJobs, setCloudJobs] = useState<CloudJob[]>([])
  const [workerStatus, setWorkerStatus] = useState<WorkerStatus>({ online: false, last_seen_at: null })
  const [activeJob, setActiveJob] = useState<CloudJob | null>(null)
  const [cloudBusy, setCloudBusy] = useState(false)
  const [cloudStatus, setCloudStatus] = useState('')
  const [cloudError, setCloudError] = useState('')
  const [jobTitle, setJobTitle] = useState('')
  const [ruleFile, setRuleFile] = useState<File | null>(null)
  const [policyFile, setPolicyFile] = useState<File | null>(null)
  const [approvedPublic, setApprovedPublic] = useState(false)
  const [lastCloudId, setLastCloudId] = useState<string | null>(null)

  const dialog = useRef<HTMLDialogElement>(null)
  const list = ordered(r),
    d = r.review,
    items = summary(r)
  const isLocal = r.id === 'imported',
    isCloud = r.id.startsWith('cloud-'),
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

  const choose = useCallback((next: Run) => {
    setRun(next)
    show(undefined)
    pick(0)
    setFilter('all')
    setStep(5)
    setMenu(false)
    setDoc({ side: 'rule', page: 1 })
    window.scrollTo(0, 0)
  }, [])

  const refreshCloud = useCallback(async (target: CloudConnection) => {
    try {
      const snap = await listJobs(target)
      setCloudJobs(snap.jobs)
      setWorkerStatus(snap.worker)
      setCloudError('')
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        clearConnection()
        setConn(null)
        setCloudJobs([])
        setWorkerStatus({ online: false, last_seen_at: null })
        setActiveJob(null)
        setCloudError('Token was rejected (401). Reconnect with a valid client token.')
      } else {
        setCloudError(e instanceof Error ? e.message : 'Could not load cloud jobs.')
      }
    }
  }, [])

  // Restore saved cloud job list after page refresh when session token is present.
  useEffect(() => {
    if (conn) void refreshCloud(conn)
  }, [conn, refreshCloud])

  const openCloudReport = useCallback(
    async (target: CloudConnection, job: CloudJob) => {
      setCloudBusy(true)
      setCloudError('')
      try {
        const rep = await getReport(target, job.id)
        setLastCloudId(job.id)
        setActiveJob(job)
        choose(jobToRun(job, rep))
      } catch (e) {
        setCloudError(e instanceof Error ? e.message : 'Could not load report.')
      } finally {
        setCloudBusy(false)
      }
    },
    [choose],
  )

  // Real polling for active cloud job (no fake animation).
  useEffect(() => {
    if (!conn || !activeJob || !ACTIVE_STATES.has(activeJob.state)) return
    let cancelled = false
    const timer = setInterval(async () => {
      try {
        const latest = await getJob(conn, activeJob.id)
        if (cancelled) return
        setActiveJob(latest)
        setCloudJobs((prev) => prev.map((j) => (j.id === latest.id ? latest : j)))
        if (latest.state === 'completed') {
          await openCloudReport(conn, latest)
        }
      } catch {
        // Keep current status; next poll retries.
      }
    }, 5000)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [conn, activeJob, openCloudReport])

  function open(p: Panel) {
    setMenu(false)
    setError('')
    setCloudError('')
    setCloudStatus('')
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
      setError('Choose a SuitsAI review.json file under 20 MB. This file could not be opened.')
    }
  }
  async function handleConnect(e: React.FormEvent) {
    e.preventDefault()
    setCloudError('')
    setCloudStatus('')
    try {
      const apiUrl = validateApiUrl(apiInput)
      const token = tokInput.trim()
      if (token.length < 16) throw new Error('Enter a valid client bearer token (min 16 characters).')
      const nextConn = { apiUrl, token }
      setCloudBusy(true)
      const snap = await listJobs(nextConn)
      saveConnection(nextConn)
      setConn(nextConn)
      setCloudJobs(snap.jobs)
      setWorkerStatus(snap.worker)
      setTokInput('')
      setCloudStatus(`Connected · ${snap.jobs.length} saved job${snap.jobs.length === 1 ? '' : 's'}.`)
    } catch (err) {
      setCloudError(err instanceof Error ? err.message : 'Could not connect to cloud API.')
    } finally {
      setCloudBusy(false)
    }
  }
  function handleDisconnect() {
    clearConnection()
    setConn(null)
    setCloudJobs([])
    setWorkerStatus({ online: false, last_seen_at: null })
    setActiveJob(null)
    setCloudError('')
    setCloudStatus('Disconnected. Token removed from this browser tab.')
  }
  async function handleUploadJob(e: React.FormEvent) {
    e.preventDefault()
    if (!conn) return
    setCloudError('')
    setCloudStatus('')
    if (!ruleFile || !policyFile) {
      setCloudError('Select both a regulation PDF and a bank policy PDF.')
      return
    }
    setCloudBusy(true)
    try {
      const [ruleBuf, policyBuf] = await Promise.all([ruleFile.arrayBuffer(), policyFile.arrayBuffer()])
      const job = await submitJob(conn, {
        title: jobTitle || `${ruleFile.name.replace(/\.pdf$/i, '')} vs ${policyFile.name.replace(/\.pdf$/i, '')}`,
        ruleBytes: new Uint8Array(ruleBuf),
        policyBytes: new Uint8Array(policyBuf),
        approvedPublicOnly: approvedPublic,
        onProgress: setCloudStatus,
      })
      setActiveJob(job)
      setCloudJobs((prev) => [job, ...prev.filter((x) => x.id !== job.id)])
      setJobTitle('')
      setRuleFile(null)
      setPolicyFile(null)
      setApprovedPublic(false)
      setCloudStatus('Queued · waiting for laptop worker to pick up this job.')
      show(undefined)
    } catch (err) {
      setCloudError(err instanceof Error ? err.message : 'Upload failed.')
      setCloudStatus('')
    } finally {
      setCloudBusy(false)
    }
  }
  async function handleDeleteCloud(job: CloudJob) {
    if (!conn) return
    if (!window.confirm(`Delete cloud job "${job.title}" and its stored report?`)) return
    setCloudBusy(true)
    setCloudError('')
    try {
      await deleteJob(conn, job.id)
      setCloudJobs((prev) => prev.filter((x) => x.id !== job.id))
      if (activeJob?.id === job.id) setActiveJob(null)
      if (lastCloudId === job.id) {
        setLastCloudId(null)
        setRun(runs.find((x) => x.id === 'local-2') || runs[0])
      }
    } catch (err) {
      setCloudError(err instanceof Error ? err.message : 'Could not delete job.')
    } finally {
      setCloudBusy(false)
    }
  }

  const workerHint = activeJob && ACTIVE_STATES.has(activeJob.state)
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

  const modeLabel = isCloud ? 'Live cloud report' : isLocal ? 'Local report' : 'Demo workspace'

  return (
    <div className="shell">
      {menu && <button className="scrim" aria-label="Close navigation" onClick={() => setMenu(false)} />}
      <aside className={menu ? 'shown' : ''}>
        <div className="brand">
          <img src="./brain.png" alt="" />
          Suits<span>AI</span>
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
              Laptop worker
              <small>
                {conn
                  ? workerStatus.online
                    ? 'Online'
                    : workerHint
                      ? 'Offline · job queued'
                      : 'Offline'
                  : 'Not connected'}
              </small>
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
            <b className="mobile">SuitsAI</b>
            <span>Workspace</span>
            <ChevronRight size={15} />
            Analysis
          </div>
          <div className="tools">
            <span className={'mode' + (isCloud ? ' live' : '')}>
              <i />
              {modeLabel}
            </span>
            <button className="icon" aria-label="About this workspace" onClick={() => open('help')}>
              <CircleHelp size={20} />
            </button>
          </div>
        </header>
        <main>
          {activeJob && activeJob.state !== 'completed' && (
            <div className={'cloudBanner ' + activeJob.state} role="status">
              <div>
                <strong>
                  <Cloud size={16} />
                  {activeJob.title}
                </strong>
                <small>
                  {formatStage(activeJob)}
                  {activeJob.state === 'queued' && !workerStatus.online ? ' (offline)' : ''}
                  {activeJob.attempts > 0 ? ` · Attempt ${activeJob.attempts}/${activeJob.max_attempts}` : ''}
                  {ACTIVE_STATES.has(activeJob.state) ? ' · Checking every 5s' : ''}
                </small>
              </div>
              <button className="link" onClick={() => open('cloud')}>
                View jobs
                <ArrowRight size={15} />
              </button>
            </div>
          )}
          <div className="heading">
            <div>
              <button className="title" onClick={() => open(conn ? 'cloud' : 'runs')}>
                <h1>{r.title}</h1>
                <ChevronDown size={22} />
              </button>
              <div className="meta">
                <span>{model(r)}</span>
                <i />
                {isCloud
                  ? 'Live cloud analysis'
                  : isLocal
                    ? 'Opened in this browser'
                    : r.sources.length
                      ? 'Demo · Public excerpts'
                      : 'Demo · Synthetic PDFs'}
                <i />
                {d.rule.pages + d.policy.pages} pages
              </div>
            </div>
            <div className="buttons">
              <button className="secondary" onClick={() => open('cloud')}>
                <Cloud />
                {conn ? 'New / live jobs' : 'Connect cloud'}
              </button>
              <button className="secondary" onClick={() => download(r)}>
                <Download />
                Export JSON
              </button>
              {!isCloud && (
                <button className="primary" onClick={() => setStep(playing ? 5 : 0)}>
                  {playing ? <X /> : <Play fill="currentColor" />}
                  {playing ? 'End replay' : 'Replay demo'}
                </button>
              )}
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
              <p>Recorded demo results · No models are running</p>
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
            {isCloud
              ? 'Live cloud report · Source PDFs deleted from D1 after completion and retained locally on the worker laptop.'
              : isLocal
                ? 'Local file · Stored in memory until you reload.'
                : 'Demo workspace · Saved test analyses. Replay uses recorded results, not live processing.'}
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
          {panel === 'cloud' && (
            <>
              {!conn ? (
                <form className="cloudForm" onSubmit={handleConnect}>
                  <p>
                    Connect with your client bearer token to upload approved public/synthetic PDFs and
                    retrieve saved reports. The token stays in this browser tab only (`sessionStorage`).
                  </p>
                  <label>
                    API URL
                    <input
                      type="url"
                      required
                      value={apiInput}
                      onChange={(e) => setApiInput(e.target.value)}
                    />
                  </label>
                  <label>
                    Client token
                    <input
                      type="password"
                      required
                      autoComplete="off"
                      placeholder="Paste client bearer token"
                      value={tokInput}
                      onChange={(e) => setTokInput(e.target.value)}
                    />
                  </label>
                  <button className="primary" type="submit" disabled={cloudBusy}>
                    <Cloud />
                    {cloudBusy ? 'Connecting…' : 'Connect'}
                  </button>
                </form>
              ) : (
                <>
                  <div className="cloudMetaBar">
                    <span className={'workerPill' + (workerStatus.online ? ' online' : '')}>
                      <i />
                      Laptop worker: {workerStatus.online ? 'Online' : 'Offline'}
                    </span>
                    <div className="buttons">
                      <button
                        className="link"
                        type="button"
                        disabled={cloudBusy}
                        onClick={() => void refreshCloud(conn)}
                      >
                        <RefreshCw size={14} />
                        Refresh
                      </button>
                      <button className="link" type="button" onClick={handleDisconnect}>
                        Disconnect
                      </button>
                    </div>
                  </div>
                  <form className="cloudForm" onSubmit={handleUploadJob}>
                    <h3>Submit two PDFs</h3>
                    <label>
                      Title (optional)
                      <input
                        type="text"
                        maxLength={120}
                        placeholder="e.g. Account closure comparison"
                        value={jobTitle}
                        onChange={(e) => setJobTitle(e.target.value)}
                      />
                    </label>
                    <label>
                      Regulation PDF (max 8 MB)
                      <input
                        type="file"
                        accept="application/pdf,.pdf"
                        onChange={(e) => setRuleFile(e.target.files?.[0] || null)}
                      />
                    </label>
                    <label>
                      Bank policy PDF (max 8 MB)
                      <input
                        type="file"
                        accept="application/pdf,.pdf"
                        onChange={(e) => setPolicyFile(e.target.files?.[0] || null)}
                      />
                    </label>
                    <label className="checkRow">
                      <input
                        type="checkbox"
                        checked={approvedPublic}
                        onChange={(e) => setApprovedPublic(e.target.checked)}
                      />
                      Both PDFs are approved public or synthetic documents (no confidential data)
                    </label>
                    <button className="primary" type="submit" disabled={cloudBusy}>
                      <Upload />
                      {cloudBusy ? 'Working…' : 'Queue analysis'}
                    </button>
                  </form>
                  <h3>Previous cloud jobs ({cloudJobs.length})</h3>
                  {cloudJobs.length === 0 ? (
                    <p>No cloud jobs yet. Upload two PDFs above to queue your first live run.</p>
                  ) : (
                    <div className="jobList">
                      {cloudJobs.map((job) => (
                        <div className="jobRow" key={job.id}>
                          <div>
                            <strong>{job.title}</strong>
                            <small>
                              <span className={'jobPill ' + job.state}>{job.state}</span>
                              {job.state !== 'completed' ? ' ' + formatStage(job) : ''} ·{' '}
                              {new Date(job.created_at).toLocaleString()}
                            </small>
                          </div>
                          <div className="buttons">
                            {job.state === 'completed' ? (
                              <button
                                className="link"
                                disabled={cloudBusy}
                                onClick={() => void openCloudReport(conn, job)}
                              >
                                Open
                              </button>
                            ) : ACTIVE_STATES.has(job.state) ? (
                              <button
                                className="link"
                                onClick={() => {
                                  setActiveJob(job)
                                  show(undefined)
                                }}
                              >
                                Watch
                              </button>
                            ) : null}
                            <button
                              className="icon"
                              aria-label={`Delete ${job.title}`}
                              disabled={cloudBusy}
                              onClick={() => void handleDeleteCloud(job)}
                            >
                              <Trash2 size={15} />
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </>
              )}
              {cloudStatus && <p className="cloudOk">{cloudStatus}</p>}
              {cloudError && <p role="alert" className="cloudErr">{cloudError}</p>}
            </>
          )}
          {panel === 'runs' && (
            <>
              <p>Saved demonstration reports (recorded outputs — separate from live cloud jobs).</p>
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
                  : 'Only cited fragments are available in cloud/local JSON reports.'}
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
              {r.sources.length >= 2 && (
                <a href={r.sources[doc.side === 'rule' ? 0 : 1]} target="_blank" rel="noreferrer">
                  Original source
                </a>
              )}
              <small className="hash">SHA-256 · {d[doc.side].source}</small>
            </>
          )}
          {panel === 'models' && (
            <>
              <p>Saved demo results for the same test inputs. Counts include held proposals.</p>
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
                Use <b>Live jobs</b> to upload two approved public or synthetic PDFs through the
                Cloudflare D1 job bridge. Jobs are processed by the outbound laptop worker running LFM3
                and Phase 28.
              </p>
              <p>
                Demo analyses are kept separate and show nine recorded test reports (fictional PDFs or
                short public excerpts). They are not assessments of any bank.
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
