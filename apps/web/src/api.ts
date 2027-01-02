import { type Run, review } from './data.ts'

export const DEFAULT_API_URL =
  ((import.meta as unknown as { env?: Record<string, string> }).env?.VITE_API_URL ||
    'https://suitsai-jobs-api.djsagarsambhwani.workers.dev').replace(/\/+$/, '')

export const MAX_PDF_BYTES = 8_000_000
export const MAX_COMBINED_BYTES = 16_000_000
export const CHUNK_BYTES = 524_288

const SESSION_URL_KEY = 'suitsai_api_url'
const SESSION_TOK_KEY = 'suitsai_client_token'

export type JobState =
  | 'uploading'
  | 'queued'
  | 'leased'
  | 'running'
  | 'completed'
  | 'failed'
  | 'expired'
  | 'cancelled'

export const ACTIVE_STATES = new Set<JobState>(['uploading', 'queued', 'leased', 'running'])

export interface CloudJob {
  id: string
  title: string
  state: JobState
  stage: string | null
  approved_public_only: boolean
  rule: { size_bytes: number; sha256: string; chunk_count: number }
  policy: { size_bytes: number; sha256: string; chunk_count: number }
  chunk_bytes: number
  attempts: number
  max_attempts: number
  lease_expires_at: number | null
  report: { size_bytes: number; sha256: string; chunk_count: number } | null
  error: { code: string; message: string } | null
  expires_at: number
  upload_expires_at: number
  created_at: number
  updated_at: number
  completed_at: number | null
}

export interface CloudConnection {
  apiUrl: string
  token: string
}

export class ApiError extends Error {
  status: number
  code: string
  constructor(status: number, code: string, message: string) {
    super(message)
    this.status = status
    this.code = code
  }
}

export function validateApiUrl(raw: string): string {
  const clean = raw.trim().replace(/\/+$/, '')
  let parsed: URL
  try {
    parsed = new URL(clean)
  } catch {
    throw new Error('Enter a valid API URL.')
  }
  if (parsed.protocol === 'https:') return clean
  if (parsed.protocol === 'http:' && (parsed.hostname === '127.0.0.1' || parsed.hostname === 'localhost')) {
    return clean
  }
  throw new Error('API URL must use https:// (http allowed only for localhost).')
}

export function loadConnection(): CloudConnection | null {
  try {
    const apiUrl = sessionStorage.getItem(SESSION_URL_KEY)
    const token = sessionStorage.getItem(SESSION_TOK_KEY)
    if (apiUrl && token) return { apiUrl: validateApiUrl(apiUrl), token }
  } catch {
    return null
  }
  return null
}

export function saveConnection(conn: CloudConnection): void {
  sessionStorage.setItem(SESSION_URL_KEY, validateApiUrl(conn.apiUrl))
  sessionStorage.setItem(SESSION_TOK_KEY, conn.token.trim())
}

export function clearConnection(): void {
  try {
    sessionStorage.removeItem(SESSION_URL_KEY)
    sessionStorage.removeItem(SESSION_TOK_KEY)
  } catch {
    // Ignore storage access errors in restricted contexts.
  }
}

export async function sha256Hex(bytes: Uint8Array): Promise<string> {
  const copy = new Uint8Array(bytes.byteLength)
  copy.set(bytes)
  const buf = await crypto.subtle.digest('SHA-256', copy.buffer)
  return [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, '0')).join('')
}

function isPdfBytes(bytes: Uint8Array): boolean {
  return (
    bytes.length >= 5 &&
    bytes[0] === 0x25 &&
    bytes[1] === 0x50 &&
    bytes[2] === 0x44 &&
    bytes[3] === 0x46 &&
    bytes[4] === 0x2d
  )
}

async function apiFetch(
  conn: CloudConnection,
  method: string,
  path: string,
  opts: { body?: BodyInit; headers?: Record<string, string> } = {},
): Promise<Response> {
  const res = await fetch(conn.apiUrl + path, {
    method,
    headers: { Authorization: `Bearer ${conn.token}`, ...opts.headers },
    body: opts.body,
  })
  if (!res.ok) {
    let code = 'request_failed'
    let message = `Request failed (HTTP ${res.status}).`
    try {
      const data = await res.json()
      if (data?.error?.code) code = data.error.code
      if (data?.error?.message) message = data.error.message
    } catch {
      // Keep generic message.
    }
    throw new ApiError(res.status, code, message)
  }
  return res
}

export interface WorkerStatus {
  online: boolean
  last_seen_at: number | null
}

export interface JobsSnapshot {
  jobs: CloudJob[]
  worker: WorkerStatus
}

export async function listJobs(conn: CloudConnection): Promise<JobsSnapshot> {
  const res = await apiFetch(conn, 'GET', '/v1/jobs?limit=50')
  const data = await res.json()
  return {
    jobs: Array.isArray(data.jobs) ? data.jobs : [],
    worker: data.worker && typeof data.worker.online === 'boolean'
      ? { online: data.worker.online, last_seen_at: data.worker.last_seen_at ?? null }
      : { online: false, last_seen_at: null },
  }
}

export async function getJob(conn: CloudConnection, id: string): Promise<CloudJob> {
  const res = await apiFetch(conn, 'GET', `/v1/jobs/${id}`)
  const data = await res.json()
  return data.job as CloudJob
}

export async function getReport(conn: CloudConnection, id: string): Promise<Run['review']> {
  const res = await apiFetch(conn, 'GET', `/v1/jobs/${id}/report`)
  const bytes = new Uint8Array(await res.arrayBuffer())
  const declared = res.headers.get('X-Report-Sha256')
  if (declared) {
    const actual = await sha256Hex(bytes)
    if (actual !== declared) throw new Error('Report checksum mismatch.')
  }
  const text = new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  return review.parse(JSON.parse(text))
}

export async function deleteJob(conn: CloudConnection, id: string): Promise<void> {
  await apiFetch(conn, 'DELETE', `/v1/jobs/${id}`)
}

export interface SubmitInput {
  title: string
  ruleBytes: Uint8Array
  policyBytes: Uint8Array
  approvedPublicOnly: boolean
  onProgress?: (label: string) => void
}

export async function submitJob(conn: CloudConnection, input: SubmitInput): Promise<CloudJob> {
  if (!input.approvedPublicOnly) {
    throw new Error('Confirm both PDFs are approved public or synthetic documents.')
  }
  const { ruleBytes, policyBytes, onProgress } = input
  for (const [label, bytes] of [
    ['Regulation', ruleBytes],
    ['Policy', policyBytes],
  ] as const) {
    if (bytes.byteLength < 1 || bytes.byteLength > MAX_PDF_BYTES) {
      throw new Error(`${label} PDF must be between 1 byte and 8 MB.`)
    }
    if (!isPdfBytes(bytes)) {
      throw new Error(`${label} file is not a valid digital PDF (%PDF- header missing).`)
    }
  }
  if (ruleBytes.byteLength + policyBytes.byteLength > MAX_COMBINED_BYTES) {
    throw new Error('Combined PDF size cannot exceed 16 MB.')
  }

  onProgress?.('Hashing PDFs…')
  const [ruleSha, policySha] = await Promise.all([sha256Hex(ruleBytes), sha256Hex(policyBytes)])
  if (ruleSha === policySha) {
    throw new Error('Choose two distinct PDFs for regulation and policy.')
  }

  const idemBytes = new Uint8Array(16)
  crypto.getRandomValues(idemBytes)
  const idemKey = [...idemBytes].map((b) => b.toString(16).padStart(2, '0')).join('')

  onProgress?.('Reserving cloud storage…')
  const createdRes = await apiFetch(conn, 'POST', '/v1/jobs', {
    headers: { 'Content-Type': 'application/json', 'Idempotency-Key': idemKey },
    body: JSON.stringify({
      title: input.title.trim().slice(0, 120) || 'Compliance review',
      approved_public_only: true,
      rule: { size_bytes: ruleBytes.byteLength, sha256: ruleSha },
      policy: { size_bytes: policyBytes.byteLength, sha256: policySha },
    }),
  })
  const job = ((await createdRes.json()).job as CloudJob)
  const chunkBytes = job.chunk_bytes || CHUNK_BYTES

  for (const [side, bytes] of [
    ['rule', ruleBytes],
    ['policy', policyBytes],
  ] as const) {
    const count = Math.ceil(bytes.byteLength / chunkBytes)
    for (let i = 0; i < count; i++) {
      onProgress?.(`Uploading ${side} (${i + 1}/${count})…`)
      const part = bytes.subarray(i * chunkBytes, (i + 1) * chunkBytes)
      const partSha = await sha256Hex(part)
      await apiFetch(conn, 'PUT', `/v1/jobs/${job.id}/files/${side}/${i}`, {
        headers: { 'Content-Type': 'application/octet-stream', 'X-Chunk-Sha256': partSha },
        body: part.slice(),
      })
    }
  }

  onProgress?.('Verifying and queueing job…')
  const finRes = await apiFetch(conn, 'POST', `/v1/jobs/${job.id}/finalize`)
  return ((await finRes.json()).job as CloudJob)
}

export function jobToRun(job: CloudJob, reviewData: Run['review']): Run {
  return {
    id: `cloud-${job.id}`,
    title: job.title,
    model: 'LFM3',
    sources: [],
    review: reviewData,
  }
}

export function formatStage(job: CloudJob): string {
  if (job.state === 'queued') return 'Queued · waiting for laptop worker'
  if (job.state === 'leased') return 'Claimed by laptop worker'
  if (job.state === 'running') {
    const labels: Record<string, string> = {
      ingesting: 'Downloading & checking PDFs',
      extracting: 'Extracting obligations',
      comparing: 'Running Phase 28 analysis',
      verifying: 'Verifying citations & drafts',
      uploading_report: 'Uploading validated report',
    }
    return labels[job.stage || ''] || 'Processing on laptop worker'
  }
  if (job.state === 'uploading') return 'Uploading PDFs'
  if (job.state === 'completed') return 'Completed'
  if (job.state === 'expired') return 'Expired (72h TTL)'
  if (job.state === 'failed') return job.error?.message || 'Processing failed'
  return job.state
}
