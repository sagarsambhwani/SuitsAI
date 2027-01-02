// SuitsAI Phase 29B Job Bridge Worker (Cloudflare Workers ES module, zero dependencies).
// Binding: JOBS_DB -> suitsai-jobs-db (D1 only; no R2, no Queue, no billing).
// Auth secret: AUTH_TOKENS_SHA256_JSON = {
//   "<sha256-hex>": { "owner": "<owner>", "role": "client" }
//                 | { "owner": "<worker-owner>", "role": "worker", "scope": "global" }
//                 | { "owner": "<worker-owner>", "role": "worker", "owners": ["<owner>"] }
// }
// Worker entries MUST explicitly declare either scope:"global" (trusted single-operator
// laptop worker across approved public/synthetic jobs) or a non-empty owners allowlist.

export const LIMITS = Object.freeze({
  MAX_PDF_BYTES: 8_000_000,
  MAX_COMBINED_BYTES: 16_000_000,
  MAX_PAGES: 200,
  MAX_EXTRACTED_CHARS: 500_000,
  CHUNK_BYTES: 524_288, // 512 KiB per D1 row (well under D1's 2 MB row cap)
  MAX_REPORT_BYTES: 2_000_000,
  MAX_ACTIVE_PDF_BYTES: 250_000_000,
  MAX_ACTIVE_PDF_JOBS: 15,
  MAX_REPORT_BUDGET_BYTES: 150_000_000,
  PDF_TTL_MS: 72 * 60 * 60 * 1000,
  UPLOAD_TTL_MS: 60 * 60 * 1000,
  LEASE_MS: 5 * 60 * 1000,
  MAX_ATTEMPTS: 3,
})

const HEX64 = /^[a-f0-9]{64}$/
const ID_RE = /^[a-f0-9]{32}$/
const SAFE_STAGE = new Set(['ingesting', 'extracting', 'comparing', 'verifying', 'uploading_report'])
const SAFE_ERROR_CODES = new Set([
  'invalid_pdf',
  'encrypted_pdf',
  'oversize_pdf',
  'page_limit_exceeded',
  'char_limit_exceeded',
  'hash_mismatch',
  'runner_error',
  'report_invalid',
  'lease_lost',
  'timeout',
  'expired',
  'max_attempts',
])

const BASE_HEADERS = Object.freeze({
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'no-referrer',
  'Cache-Control': 'no-store',
})

function corsHeaders(env, req) {
  const allowed = env?.ALLOWED_ORIGIN
  const origin = req?.headers?.get('Origin')
  if (!allowed || !origin || origin !== allowed) return {}
  return {
    'Access-Control-Allow-Origin': allowed,
    'Access-Control-Allow-Headers': 'Authorization, Content-Type, Idempotency-Key, X-Chunk-Sha256',
    'Access-Control-Allow-Methods': 'GET, POST, PUT, DELETE, OPTIONS',
    'Access-Control-Expose-Headers': 'X-Report-Sha256',
    Vary: 'Origin',
  }
}

function json(status, body, env, req) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json; charset=utf-8', ...BASE_HEADERS, ...corsHeaders(env, req) },
  })
}

function err(status, code, message, env, req) {
  return json(status, { error: { code, message } }, env, req)
}

function hex(buf) {
  const bytes = buf instanceof Uint8Array ? buf : new Uint8Array(buf)
  let out = ''
  for (let i = 0; i < bytes.length; i++) out += bytes[i].toString(16).padStart(2, '0')
  return out
}

function randomHex(nBytes) {
  const bytes = new Uint8Array(nBytes)
  crypto.getRandomValues(bytes)
  return hex(bytes)
}

async function sha256Bytes(bytes) {
  return hex(await crypto.subtle.digest('SHA-256', bytes))
}

async function sha256Text(text) {
  return sha256Bytes(new TextEncoder().encode(text))
}

function timingSafeEqualHex(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length) return false
  let diff = 0
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i)
  return diff === 0
}

function isPdfSignature(bytes) {
  return (
    bytes.length >= 5 &&
    bytes[0] === 0x25 && // %
    bytes[1] === 0x50 && // P
    bytes[2] === 0x44 && // D
    bytes[3] === 0x46 && // F
    bytes[4] === 0x2d // -
  )
}

function toBytes(value) {
  if (value instanceof Uint8Array) return value
  if (value instanceof ArrayBuffer) return new Uint8Array(value)
  if (Array.isArray(value)) return new Uint8Array(value)
  return new Uint8Array(0)
}

function expectedChunkCount(size) {
  return Math.ceil(size / LIMITS.CHUNK_BYTES)
}

function expectedChunkLength(totalSize, chunkIndex) {
  const count = expectedChunkCount(totalSize)
  if (!Number.isInteger(chunkIndex) || chunkIndex < 0 || chunkIndex >= count) return 0
  if (chunkIndex < count - 1) return LIMITS.CHUNK_BYTES
  return totalSize - chunkIndex * LIMITS.CHUNK_BYTES
}

function sanitizeText(value, maxLen) {
  if (typeof value !== 'string') return ''
  return value.replace(/[\r\n\t\x00-\x1f\x7f]+/g, ' ').trim().slice(0, maxLen)
}

function parseWorkerScope(entry) {
  if (entry.scope === 'global') return { scope: 'global', owners: null }
  if (
    Array.isArray(entry.owners) &&
    entry.owners.length > 0 &&
    entry.owners.every((o) => typeof o === 'string' && o.trim().length > 0)
  ) {
    return { scope: 'owners', owners: [...new Set(entry.owners.map((o) => o.trim()))] }
  }
  return null
}

function workerCanAccessOwner(auth, owner) {
  if (auth.scope === 'global') return true
  return Array.isArray(auth.owners) && auth.owners.includes(owner)
}

async function authenticate(req, env) {
  const rawMap = env?.AUTH_TOKENS_SHA256_JSON
  if (!rawMap) return { status: 503, code: 'auth_not_configured', message: 'Authentication is not configured.' }
  let registry
  try {
    registry = JSON.parse(rawMap)
    if (!registry || typeof registry !== 'object' || Array.isArray(registry)) throw new Error('bad')
  } catch {
    return { status: 503, code: 'auth_not_configured', message: 'Authentication configuration is invalid.' }
  }
  const header = req.headers.get('Authorization') || ''
  if (!header.startsWith('Bearer ')) {
    return { status: 401, code: 'unauthorized', message: 'Bearer token required.' }
  }
  const token = header.slice(7).trim()
  if (token.length < 16 || token.length > 256) {
    return { status: 401, code: 'unauthorized', message: 'Invalid bearer token.' }
  }
  const digest = await sha256Text(token)
  let match = null
  // Always compare every configured entry to avoid early-exit timing leaks.
  for (const [key, entry] of Object.entries(registry)) {
    if (!HEX64.test(key) || !entry || typeof entry !== 'object') continue
    if (entry.role !== 'client' && entry.role !== 'worker') continue
    if (typeof entry.owner !== 'string' || !entry.owner.trim()) continue
    if (entry.role === 'worker') {
      const ws = parseWorkerScope(entry)
      if (!ws) continue
      if (timingSafeEqualHex(digest, key)) match = { owner: entry.owner.trim(), role: 'worker', ...ws }
    } else if (timingSafeEqualHex(digest, key)) {
      match = { owner: entry.owner.trim(), role: 'client', scope: 'owner', owners: [entry.owner.trim()] }
    }
  }
  if (!match) return { status: 401, code: 'unauthorized', message: 'Invalid bearer token.' }
  return { ok: true, ...match }
}

function publicJob(row) {
  if (!row) return null
  return {
    id: row.id,
    title: row.title,
    state: row.state,
    stage: row.stage,
    approved_public_only: Boolean(row.approved_public_only),
    rule: { size_bytes: row.rule_size, sha256: row.rule_sha256, chunk_count: row.rule_chunks },
    policy: { size_bytes: row.policy_size, sha256: row.policy_sha256, chunk_count: row.policy_chunks },
    chunk_bytes: LIMITS.CHUNK_BYTES,
    attempts: row.attempts,
    max_attempts: row.max_attempts,
    lease_expires_at: row.lease_expires_at,
    report: row.report_size != null
      ? { size_bytes: row.report_size, sha256: row.report_sha256, chunk_count: row.report_chunks }
      : null,
    error: row.error_code ? { code: row.error_code, message: row.error_message || '' } : null,
    expires_at: row.expires_at,
    upload_expires_at: row.upload_expires_at,
    created_at: row.created_at,
    updated_at: row.updated_at,
    completed_at: row.completed_at,
  }
}

// Streams request body while enforcing maxBytes even when Content-Length is missing or spoofed.
async function readStreamBounded(req, maxBytes, allowEmpty = false) {
  const lenHeader = req.headers.get('Content-Length')
  if (lenHeader !== null) {
    const declared = Number(lenHeader)
    if (!Number.isInteger(declared) || declared < 0 || declared > maxBytes) {
      return { error: 'Body size out of range.' }
    }
  }
  if (!req.body) {
    return allowEmpty ? { bytes: new Uint8Array(0) } : { error: 'Body is empty.' }
  }
  const reader = req.body.getReader()
  const parts = []
  let total = 0
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      const chunk = value instanceof Uint8Array ? value : new Uint8Array(value)
      total += chunk.byteLength
      if (total > maxBytes) {
        await reader.cancel().catch(() => {})
        return { error: 'Body exceeds maximum allowed size.' }
      }
      if (chunk.byteLength > 0) parts.push(chunk)
    }
  } finally {
    reader.releaseLock()
  }
  if (!allowEmpty && total < 1) return { error: 'Body is empty.' }
  const merged = new Uint8Array(total)
  let off = 0
  for (const p of parts) {
    merged.set(p, off)
    off += p.byteLength
  }
  return { bytes: merged }
}

async function readJsonBody(req, maxBytes = 64_000) {
  const read = await readStreamBounded(req, maxBytes, false)
  if (read.error) return { error: read.error }
  let text
  try {
    text = new TextDecoder('utf-8', { fatal: true }).decode(read.bytes)
  } catch {
    return { error: 'Body must be valid UTF-8.' }
  }
  try {
    const value = JSON.parse(text)
    if (!value || typeof value !== 'object' || Array.isArray(value)) return { error: 'Expected JSON object.' }
    return { value }
  } catch {
    return { error: 'Invalid JSON.' }
  }
}

async function readBinaryBody(req, maxBytes) {
  const read = await readStreamBounded(req, maxBytes, false)
  if (read.error) return { error: read.error }
  return { bytes: read.bytes }
}

export async function createDigestRunner() {
  if (typeof crypto?.DigestStream === 'function') {
    const stream = new crypto.DigestStream('SHA-256')
    const writer = stream.getWriter()
    return {
      async update(bytes) {
        await writer.write(bytes)
      },
      async finish() {
        await writer.close()
        return hex(await stream.digest)
      },
    }
  }
  const parts = []
  let total = 0
  return {
    async update(bytes) {
      parts.push(bytes)
      total += bytes.byteLength
    },
    async finish() {
      const merged = new Uint8Array(total)
      let off = 0
      for (const p of parts) {
        merged.set(p, off)
        off += p.byteLength
      }
      return sha256Bytes(merged)
    },
  }
}

async function verifyStoredPdfSide(db, jobId, side, expectedSize, expectedSha, expectedCount) {
  let total = 0
  const hasher = await createDigestRunner()
  for (let i = 0; i < expectedCount; i++) {
    const row = await db
      .prepare('SELECT size_bytes, sha256, data FROM pdf_chunks WHERE job_id = ? AND side = ? AND chunk_index = ?')
      .bind(jobId, side, i)
      .first()
    if (!row) return { ok: false, reason: `Missing ${side} chunk ${i}.` }
    const bytes = toBytes(row.data)
    const wantLen = expectedChunkLength(expectedSize, i)
    if (bytes.byteLength !== wantLen || row.size_bytes !== wantLen) {
      return { ok: false, reason: `Invalid ${side} chunk ${i} length.` }
    }
    if (i === 0 && !isPdfSignature(bytes)) {
      return { ok: false, reason: `${side} file is not a valid PDF.` }
    }
    const chunkSha = await sha256Bytes(bytes)
    if (chunkSha !== row.sha256) {
      return { ok: false, reason: `${side} chunk ${i} hash mismatch.` }
    }
    await hasher.update(bytes)
    total += bytes.byteLength
  }
  if (total !== expectedSize) return { ok: false, reason: `${side} byte count mismatch.` }
  const extra = await db
    .prepare('SELECT COUNT(*) AS n FROM pdf_chunks WHERE job_id = ? AND side = ?')
    .bind(jobId, side)
    .first()
  if ((extra?.n ?? 0) !== expectedCount) return { ok: false, reason: `Unexpected ${side} chunk count.` }
  const fullSha = await hasher.finish()
  if (fullSha !== expectedSha) return { ok: false, reason: `${side} SHA-256 mismatch.` }
  return { ok: true }
}

// --- Exact apps/web/src/data.ts review schema mirror ---
const isPlainObj = (v) => Boolean(v && typeof v === 'object' && !Array.isArray(v))
const isNonNegInt = (v) => Number.isInteger(v) && v >= 0
const isPosInt = (v) => Number.isInteger(v) && v >= 1
const isStringArray = (v) => Array.isArray(v) && v.every((x) => typeof x === 'string')
const isNonNegIntArray = (v) => Array.isArray(v) && v.every(isNonNegInt)

function validateQuote(q) {
  if (!isPlainObj(q)) return 'Quote must be an object.'
  if (!isPosInt(q.page) || !isNonNegInt(q.start) || !isNonNegInt(q.end)) return 'Invalid quote offsets.'
  if (typeof q.text !== 'string') return 'Quote text must be a string.'
  return null
}

function validateSite(site) {
  if (!isPlainObj(site)) return 'Site must be an object.'
  const actionErr = validateQuote(site.action)
  if (actionErr) return `site.action: ${actionErr}`
  if (!Array.isArray(site.variants)) return 'site.variants must be an array.'
  for (const v of site.variants) {
    if (!isPlainObj(v) || !isPlainObj(v.fields) || !isStringArray(v.windows)) {
      return 'Invalid site variant.'
    }
    for (const [fk, fv] of Object.entries(v.fields)) {
      if (typeof fk !== 'string') return 'Invalid site variant field key.'
      const fe = validateQuote(fv)
      if (fe) return `site.variant.fields.${fk}: ${fe}`
    }
  }
  if (typeof site.disagreement !== 'boolean') return 'site.disagreement must be a boolean.'
  if (!isNonNegIntArray(site.overlaps)) return 'site.overlaps must be non-negative integers.'
  return null
}

function validateExtraction(ext, expectedSource) {
  if (!isPlainObj(ext)) return 'Extraction object missing.'
  if (typeof ext.source !== 'string' || !HEX64.test(ext.source) || ext.source !== expectedSource) {
    return 'Report source SHA-256 does not match uploaded PDF.'
  }
  if (ext.status !== 'unreviewed_candidates') return 'Unexpected extraction status.'
  if (!isPosInt(ext.pages) || ext.pages > LIMITS.MAX_PAGES) return 'Report page count out of bounds.'
  for (const key of ['covered_pages', 'available', 'selected', 'skipped', 'duplicates', 'disagreements']) {
    if (!isNonNegInt(ext[key])) return `Extraction ${key} must be a non-negative integer.`
  }
  if (!isNonNegIntArray(ext.unseen_by_page) || ext.unseen_by_page.length !== ext.pages) {
    return 'Extraction unseen_by_page must match page count.'
  }
  for (const key of ['invalid', 'empty', 'rejected']) {
    if (!isStringArray(ext[key])) return `Extraction ${key} must be a string array.`
  }
  if (!Array.isArray(ext.sites)) return 'Extraction sites must be an array.'
  for (const s of ext.sites) {
    const se = validateSite(s)
    if (se) return se
  }
  return null
}

export function validateReviewReport(obj, job) {
  if (!isPlainObj(obj)) return 'Report must be a JSON object.'
  if (obj.review_required !== true) return 'Report must preserve review_required=true.'
  const ruleErr = validateExtraction(obj.rule, job.rule_sha256)
  if (ruleErr) return `rule: ${ruleErr}`
  const policyErr = validateExtraction(obj.policy, job.policy_sha256)
  if (policyErr) return `policy: ${policyErr}`
  if (!isNonNegIntArray(obj.uncovered)) return 'Report uncovered must be non-negative integers.'
  if (!Array.isArray(obj.comparisons)) return 'Report comparisons must be an array.'
  for (const c of obj.comparisons) {
    if (!isPlainObj(c)) return 'Invalid comparison entry.'
    if (typeof c.input !== 'string' || !isNonNegInt(c.page) || !isNonNegIntArray(c.policy_pages)) {
      return 'Invalid comparison fields.'
    }
    if (c.count !== null && !isNonNegInt(c.count)) return 'Invalid comparison count.'
  }
  if (!Array.isArray(obj.findings)) return 'Report findings must be an array.'
  for (const f of obj.findings) {
    if (!isPlainObj(f)) return 'Invalid finding entry.'
    if (!isPosInt(f.page) || typeof f.input !== 'string') return 'Finding page or input invalid.'
    if (!['gap', 'aligned', 'insufficient', 'review'].includes(f.status)) return 'Invalid finding status.'
    if (!['gap', 'aligned', 'insufficient'].includes(f.proposed)) return 'Invalid finding proposed verdict.'
    if (typeof f.reason !== 'string' || typeof f.draft !== 'string' || !isStringArray(f.flags)) {
      return 'Finding missing reason, draft, or flags.'
    }
    if (!isPlainObj(f.links) || !isNonNegIntArray(f.links.rule) || !isNonNegIntArray(f.links.policy)) {
      return 'Finding links invalid.'
    }
    if (!isPlainObj(f.quotes)) return 'Finding quotes missing.'
    for (const side of ['rule', 'policy']) {
      if (!(side in f.quotes)) return `Finding quotes.${side} missing.`
      if (f.quotes[side] !== null) {
        const qe = validateQuote(f.quotes[side])
        if (qe) return `finding.quotes.${side}: ${qe}`
      }
    }
    if ((f.status !== 'gap' || f.flags.length > 0) && f.draft !== '') {
      return 'Unverified or non-gap finding cannot contain a draft.'
    }
  }
  return null
}

// Atomically transition an active job to a terminal non-completed state ('expired' or 'failed').
// Updates storage_budget and jobs FIRST, then deletes chunks ONLY if the transition actually succeeded.
// Completed jobs can NEVER match the state predicates, so their report_chunks and budgets are safe.
async function terminateActiveJob(db, jobId, nextState, code, message, now, { states = ['uploading', 'queued', 'leased', 'running'], extraWhere = '', extraArgs = [] } = {}) {
  const stateList = states.map((s) => `'${s}'`).join(', ')
  const pred = `id = ? AND state IN (${stateList})${extraWhere}`
  const predArgs = [jobId, ...extraArgs]
  const res = await db.batch([
    db
      .prepare(
        `UPDATE storage_budget
         SET active_pdf_bytes = MAX(0, active_pdf_bytes - COALESCE((
               SELECT reserved_pdf_bytes FROM jobs WHERE ${pred} AND reserved_pdf_bytes > 0
             ), 0)),
             active_pdf_jobs = MAX(0, active_pdf_jobs - CASE WHEN EXISTS (
               SELECT 1 FROM jobs WHERE ${pred} AND reserved_pdf_bytes > 0
             ) THEN 1 ELSE 0 END),
             updated_at = ?
         WHERE id = 1 AND EXISTS (SELECT 1 FROM jobs WHERE ${pred})`
      )
      .bind(...predArgs, ...predArgs, now, ...predArgs),
    db
      .prepare(
        `UPDATE jobs
         SET state = ?, stage = NULL, reserved_pdf_bytes = 0,
             lease_token_hash = NULL, lease_expires_at = NULL,
             error_code = ?, error_message = ?, updated_at = ?
         WHERE changes() = 1 AND ${pred}`
      )
      .bind(nextState, code, message, now, ...predArgs),
    db
      .prepare(
        `DELETE FROM pdf_chunks
         WHERE job_id = ?
           AND EXISTS (SELECT 1 FROM jobs WHERE id = ? AND state = ?)`
      )
      .bind(jobId, jobId, nextState),
    db
      .prepare(
        `DELETE FROM report_chunks
         WHERE job_id = ?
           AND EXISTS (SELECT 1 FROM jobs WHERE id = ? AND state = ?)`
      )
      .bind(jobId, jobId, nextState),
  ])
  return (res[1]?.meta?.changes ?? 0) === 1
}

// Atomically requeue an expired lease only while still active, expired, under max_attempts, and inside 72h TTL.
// Deletes report_chunks for that exact abandoned attempt ONLY after the UPDATE succeeds (never before!).
async function requeueExpiredLease(db, jobId, attempt, now) {
  const res = await db.batch([
    db
      .prepare(
        `UPDATE jobs
         SET state = 'queued', stage = NULL, worker_id = NULL,
             lease_token_hash = NULL, lease_expires_at = NULL,
             error_code = 'lease_lost', error_message = 'Worker lease expired; job re-queued.',
             updated_at = ?
         WHERE id = ? AND state IN ('leased', 'running')
           AND lease_expires_at <= ? AND expires_at > ? AND attempts = ? AND attempts < max_attempts`
      )
      .bind(now, jobId, now, now, attempt),
    db
      .prepare(
        `DELETE FROM report_chunks
         WHERE changes() = 1 AND job_id = ? AND attempt = ?
           AND EXISTS (SELECT 1 FROM jobs WHERE id = ? AND state = 'queued' AND attempts = ?)`
      )
      .bind(jobId, attempt, jobId, attempt),
  ])
  return (res[0]?.meta?.changes ?? 0) === 1
}

export async function runCleanup(env, now = Date.now()) {
  const db = env.JOBS_DB
  let expiredCount = 0
  let requeuedCount = 0

  // 1. Expire abandoned uploads past upload_expires_at.
  const staleUploads = await db
    .prepare(`SELECT id FROM jobs WHERE state = 'uploading' AND upload_expires_at <= ? LIMIT 50`)
    .bind(now)
    .all()
  for (const row of staleUploads.results || []) {
    const ok = await terminateActiveJob(
      db, row.id, 'expired', 'expired', 'Upload timed out before finalization.', now,
      { states: ['uploading'], extraWhere: ' AND upload_expires_at <= ?', extraArgs: [now] }
    )
    if (ok) expiredCount++
  }

  // 2. Expire queued/leased/running jobs past 72h PDF retention TTL.
  const ttlExpired = await db
    .prepare(`SELECT id FROM jobs WHERE state IN ('queued', 'leased', 'running') AND expires_at <= ? LIMIT 50`)
    .bind(now)
    .all()
  for (const row of ttlExpired.results || []) {
    const ok = await terminateActiveJob(
      db, row.id, 'expired', 'expired', 'Temporary PDFs expired after 72 hours.', now,
      { states: ['queued', 'leased', 'running'], extraWhere: ' AND expires_at <= ?', extraArgs: [now] }
    )
    if (ok) expiredCount++
  }

  // 3. Requeue or fail expired leases still within 72h TTL.
  const staleLeases = await db
    .prepare(
      `SELECT id, attempts, max_attempts FROM jobs
       WHERE state IN ('leased', 'running') AND lease_expires_at <= ? AND expires_at > ?
       LIMIT 50`
    )
    .bind(now, now)
    .all()
  for (const row of staleLeases.results || []) {
    if (row.attempts < row.max_attempts) {
      if (await requeueExpiredLease(db, row.id, row.attempts, now)) requeuedCount++
    } else {
      const ok = await terminateActiveJob(
        db, row.id, 'failed', 'max_attempts', 'Maximum processing attempts exceeded after lease expiry.', now,
        {
          states: ['leased', 'running'],
          extraWhere: ' AND lease_expires_at <= ? AND attempts = ? AND attempts >= max_attempts',
          extraArgs: [now, row.attempts],
        }
      )
      if (ok) expiredCount++
    }
  }

  return { expiredCount, requeuedCount }
}

async function handleCreateJob(req, env, auth, now) {
  await runCleanup(env, now)
  const parsed = await readJsonBody(req)
  if (parsed.error) return err(400, 'bad_request', parsed.error, env, req)
  const body = parsed.value

  if (body.approved_public_only !== true) {
    return err(400, 'public_only_required', 'Only approved public or synthetic pairs are allowed.', env, req)
  }
  const rule = body.rule
  const policy = body.policy
  if (!rule || !policy || typeof rule !== 'object' || typeof policy !== 'object') {
    return err(400, 'bad_request', 'Both rule and policy descriptors are required.', env, req)
  }
  for (const [label, desc] of [['rule', rule], ['policy', policy]]) {
    if (!Number.isInteger(desc.size_bytes) || desc.size_bytes < 1 || desc.size_bytes > LIMITS.MAX_PDF_BYTES) {
      return err(400, 'oversize_pdf', `${label} size_bytes must be between 1 and ${LIMITS.MAX_PDF_BYTES}.`, env, req)
    }
    if (typeof desc.sha256 !== 'string' || !HEX64.test(desc.sha256)) {
      return err(400, 'bad_request', `${label} sha256 must be 64 lowercase hex characters.`, env, req)
    }
  }
  if (rule.sha256 === policy.sha256) {
    return err(400, 'duplicate_sources', 'Choose distinct regulation and policy PDFs.', env, req)
  }
  const combined = rule.size_bytes + policy.size_bytes
  if (combined > LIMITS.MAX_COMBINED_BYTES) {
    return err(400, 'oversize_job', `Combined PDF size exceeds ${LIMITS.MAX_COMBINED_BYTES} bytes.`, env, req)
  }

  const idemRaw = req.headers.get('Idempotency-Key')
  const idempotencyKey = idemRaw ? sanitizeText(idemRaw, 128) : null
  if (idempotencyKey) {
    const existing = await env.JOBS_DB
      .prepare('SELECT * FROM jobs WHERE owner = ? AND idempotency_key = ?')
      .bind(auth.owner, idempotencyKey)
      .first()
    if (existing) return json(200, { job: publicJob(existing), idempotent_replay: true }, env, req)
  }

  const title = sanitizeText(body.title, 120) || 'Compliance review job'
  const id = randomHex(16)
  const ruleChunks = expectedChunkCount(rule.size_bytes)
  const policyChunks = expectedChunkCount(policy.size_bytes)
  const expiresAt = now + LIMITS.PDF_TTL_MS
  const uploadExpiresAt = now + LIMITS.UPLOAD_TTL_MS

  try {
    const results = await env.JOBS_DB.batch([
      env.JOBS_DB
        .prepare(
          `UPDATE storage_budget
           SET active_pdf_bytes = active_pdf_bytes + ?,
               active_pdf_jobs = active_pdf_jobs + 1,
               updated_at = ?
           WHERE id = 1
             AND active_pdf_bytes + ? <= max_pdf_bytes
             AND active_pdf_jobs < max_pdf_jobs`
        )
        .bind(combined, now, combined),
      env.JOBS_DB
        .prepare(
          `INSERT INTO jobs (
             id, owner, idempotency_key, title, approved_public_only, state,
             rule_size, rule_sha256, rule_chunks, policy_size, policy_sha256, policy_chunks,
             reserved_pdf_bytes, max_attempts, expires_at, upload_expires_at, created_at, updated_at
           )
           SELECT ?, ?, ?, ?, 1, 'uploading', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
           WHERE changes() = 1`
        )
        .bind(
          id, auth.owner, idempotencyKey, title,
          rule.size_bytes, rule.sha256, ruleChunks,
          policy.size_bytes, policy.sha256, policyChunks,
          combined, LIMITS.MAX_ATTEMPTS, expiresAt, uploadExpiresAt, now, now
        ),
    ])
    if ((results[0]?.meta?.changes ?? 0) !== 1 || (results[1]?.meta?.changes ?? 0) !== 1) {
      return err(507, 'storage_full', 'Temporary storage capacity is full. Retry after active jobs finish.', env, req)
    }
  } catch (e) {
    if (idempotencyKey && String(e?.message || e).includes('UNIQUE')) {
      const existing = await env.JOBS_DB
        .prepare('SELECT * FROM jobs WHERE owner = ? AND idempotency_key = ?')
        .bind(auth.owner, idempotencyKey)
        .first()
      if (existing) return json(200, { job: publicJob(existing), idempotent_replay: true }, env, req)
    }
    throw e
  }

  const created = await env.JOBS_DB.prepare('SELECT * FROM jobs WHERE id = ?').bind(id).first()
  return json(201, { job: publicJob(created) }, env, req)
}

async function handleUploadPdfChunk(req, env, auth, jobId, side, chunkIdx, now) {
  const job = await env.JOBS_DB
    .prepare('SELECT * FROM jobs WHERE id = ? AND owner = ?')
    .bind(jobId, auth.owner)
    .first()
  if (!job) return err(404, 'not_found', 'Job not found.', env, req)
  if (job.state !== 'uploading') return err(409, 'invalid_state', 'Job is not accepting uploads.', env, req)
  if (job.upload_expires_at <= now) {
    await terminateActiveJob(
      env.JOBS_DB, jobId, 'expired', 'expired', 'Upload timed out before finalization.', now,
      { states: ['uploading'], extraWhere: ' AND upload_expires_at <= ?', extraArgs: [now] }
    )
    return err(410, 'expired', 'Upload window has expired.', env, req)
  }

  const totalSize = side === 'rule' ? job.rule_size : job.policy_size
  const wantLen = expectedChunkLength(totalSize, chunkIdx)
  if (!wantLen) return err(400, 'bad_chunk_index', 'Chunk index out of range.', env, req)

  const read = await readBinaryBody(req, LIMITS.CHUNK_BYTES)
  if (read.error) return err(400, 'bad_chunk', read.error, env, req)
  const bytes = read.bytes
  if (bytes.byteLength !== wantLen) {
    return err(400, 'bad_chunk_size', `Expected ${wantLen} bytes for chunk ${chunkIdx}.`, env, req)
  }
  if (chunkIdx === 0 && !isPdfSignature(bytes)) {
    return err(400, 'invalid_pdf', 'File must begin with a valid %PDF- signature.', env, req)
  }
  const chunkSha = await sha256Bytes(bytes)
  const declaredChunkSha = req.headers.get('X-Chunk-Sha256')
  if (declaredChunkSha && declaredChunkSha !== chunkSha) {
    return err(400, 'hash_mismatch', 'Chunk SHA-256 mismatch.', env, req)
  }

  const existing = await env.JOBS_DB
    .prepare('SELECT size_bytes, sha256 FROM pdf_chunks WHERE job_id = ? AND side = ? AND chunk_index = ?')
    .bind(jobId, side, chunkIdx)
    .first()
  if (existing) {
    if (existing.size_bytes === bytes.byteLength && existing.sha256 === chunkSha) {
      return json(200, { ok: true, idempotent_replay: true, chunk_index: chunkIdx, sha256: chunkSha }, env, req)
    }
    return err(409, 'chunk_conflict', 'Chunk already uploaded with different content.', env, req)
  }

  const ins = await env.JOBS_DB
    .prepare(
      `INSERT INTO pdf_chunks (job_id, side, chunk_index, size_bytes, sha256, data, created_at)
       SELECT ?, ?, ?, ?, ?, ?, ?
       WHERE EXISTS (SELECT 1 FROM jobs WHERE id = ? AND owner = ? AND state = 'uploading' AND upload_expires_at > ?)`
    )
    .bind(jobId, side, chunkIdx, bytes.byteLength, chunkSha, bytes, now, jobId, auth.owner, now)
    .run()
  if ((ins?.meta?.changes ?? 0) !== 1) {
    return err(409, 'invalid_state', 'Job is no longer accepting uploads.', env, req)
  }

  return json(200, { ok: true, chunk_index: chunkIdx, size_bytes: bytes.byteLength, sha256: chunkSha }, env, req)
}

async function handleFinalizeJob(req, env, auth, jobId, now) {
  const job = await env.JOBS_DB
    .prepare('SELECT * FROM jobs WHERE id = ? AND owner = ?')
    .bind(jobId, auth.owner)
    .first()
  if (!job) return err(404, 'not_found', 'Job not found.', env, req)
  if (job.state === 'queued') return json(200, { job: publicJob(job), idempotent_replay: true }, env, req)
  if (job.state !== 'uploading') return err(409, 'invalid_state', 'Job cannot be finalized.', env, req)
  if (job.upload_expires_at <= now) {
    await terminateActiveJob(
      env.JOBS_DB, jobId, 'expired', 'expired', 'Upload timed out before finalization.', now,
      { states: ['uploading'], extraWhere: ' AND upload_expires_at <= ?', extraArgs: [now] }
    )
    return err(410, 'expired', 'Upload window has expired.', env, req)
  }

  const ruleCheck = await verifyStoredPdfSide(
    env.JOBS_DB, jobId, 'rule', job.rule_size, job.rule_sha256, job.rule_chunks
  )
  if (!ruleCheck.ok) return err(422, 'invalid_upload', ruleCheck.reason, env, req)

  const policyCheck = await verifyStoredPdfSide(
    env.JOBS_DB, jobId, 'policy', job.policy_size, job.policy_sha256, job.policy_chunks
  )
  if (!policyCheck.ok) return err(422, 'invalid_upload', policyCheck.reason, env, req)

  const finUpdate = await env.JOBS_DB
    .prepare(
      `UPDATE jobs SET state = 'queued', updated_at = ?
       WHERE id = ? AND owner = ? AND state = 'uploading' AND upload_expires_at > ?`
    )
    .bind(now, jobId, auth.owner, now)
    .run()
  if ((finUpdate?.meta?.changes ?? 0) !== 1) {
    const fresh = await env.JOBS_DB.prepare('SELECT * FROM jobs WHERE id = ? AND owner = ?').bind(jobId, auth.owner).first()
    if (fresh?.state === 'queued') return json(200, { job: publicJob(fresh), idempotent_replay: true }, env, req)
    return err(410, 'expired', 'Upload window expired before finalization.', env, req)
  }

  const updated = await env.JOBS_DB.prepare('SELECT * FROM jobs WHERE id = ?').bind(jobId).first()
  return json(200, { job: publicJob(updated) }, env, req)
}

async function handleGetReport(env, req, auth, jobId) {
  const job = await env.JOBS_DB
    .prepare('SELECT * FROM jobs WHERE id = ? AND owner = ?')
    .bind(jobId, auth.owner)
    .first()
  if (!job) return err(404, 'not_found', 'Job not found.', env, req)
  if (job.state !== 'completed' || job.report_chunks == null) {
    return err(409, 'report_unavailable', 'Report is not ready for this job.', env, req)
  }
  const chunks = []
  for (let i = 0; i < job.report_chunks; i++) {
    const row = await env.JOBS_DB
      .prepare('SELECT data FROM report_chunks WHERE job_id = ? AND attempt = ? AND chunk_index = ?')
      .bind(jobId, job.attempts, i)
      .first()
    if (!row) return err(500, 'report_corrupt', 'Stored report is incomplete.', env, req)
    chunks.push(toBytes(row.data))
  }
  const merged = new Uint8Array(job.report_size)
  let off = 0
  for (const c of chunks) {
    merged.set(c, off)
    off += c.byteLength
  }
  return new Response(merged, {
    status: 200,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'X-Report-Sha256': job.report_sha256,
      ...BASE_HEADERS,
      ...corsHeaders(env, req),
    },
  })
}

async function handleDeleteJob(env, req, auth, jobId, now) {
  const res = await env.JOBS_DB.batch([
    env.JOBS_DB
      .prepare(
        `UPDATE storage_budget
         SET active_pdf_bytes = MAX(0, active_pdf_bytes - COALESCE((SELECT reserved_pdf_bytes FROM jobs WHERE id = ? AND owner = ?), 0)),
             active_pdf_jobs = MAX(0, active_pdf_jobs - CASE WHEN EXISTS (SELECT 1 FROM jobs WHERE id = ? AND owner = ? AND reserved_pdf_bytes > 0) THEN 1 ELSE 0 END),
             used_report_bytes = MAX(0, used_report_bytes - COALESCE((SELECT report_bytes_charged FROM jobs WHERE id = ? AND owner = ?), 0)),
             updated_at = ?
         WHERE id = 1 AND EXISTS (SELECT 1 FROM jobs WHERE id = ? AND owner = ?)`
      )
      .bind(jobId, auth.owner, jobId, auth.owner, jobId, auth.owner, now, jobId, auth.owner),
    env.JOBS_DB
      .prepare(
        `DELETE FROM pdf_chunks
         WHERE changes() = 1 AND job_id = ? AND EXISTS (SELECT 1 FROM jobs WHERE id = ? AND owner = ?)`
      )
      .bind(jobId, jobId, auth.owner),
    env.JOBS_DB
      .prepare(
        `DELETE FROM report_chunks
         WHERE job_id = ? AND EXISTS (SELECT 1 FROM jobs WHERE id = ? AND owner = ?)`
      )
      .bind(jobId, jobId, auth.owner),
    env.JOBS_DB
      .prepare(`DELETE FROM jobs WHERE id = ? AND owner = ?`)
      .bind(jobId, auth.owner),
  ])
  if ((res[3]?.meta?.changes ?? 0) !== 1) {
    return err(404, 'not_found', 'Job not found.', env, req)
  }
  return json(200, { ok: true, deleted: jobId }, env, req)
}

async function verifyWorkerLease(db, auth, jobId, leaseToken, attempt, now, env, req) {
  if (typeof leaseToken !== 'string' || !HEX64.test(leaseToken) || !Number.isInteger(attempt) || attempt < 1) {
    return { error: err(400, 'bad_lease', 'Valid lease_token and attempt are required.', env, req) }
  }
  const job = await db.prepare('SELECT * FROM jobs WHERE id = ?').bind(jobId).first()
  if (!job || !workerCanAccessOwner(auth, job.owner)) {
    return { error: err(404, 'not_found', 'Job not found.', env, req) }
  }
  if (!['leased', 'running'].includes(job.state) || !job.lease_token_hash || job.attempts !== attempt) {
    return { error: err(409, 'stale_lease', 'Lease is no longer active.', env, req) }
  }
  if (job.lease_expires_at <= now || job.expires_at <= now) {
    return { error: err(409, 'stale_lease', 'Lease has expired.', env, req) }
  }
  const presentedHash = await sha256Text(leaseToken)
  if (!timingSafeEqualHex(presentedHash, job.lease_token_hash)) {
    return { error: err(409, 'stale_lease', 'Lease token does not match active attempt.', env, req) }
  }
  return { job, leaseTokenHash: presentedHash }
}

async function handleWorkerClaim(req, env, auth, now) {
  await runCleanup(env, now)
  const parsed = await readJsonBody(req)
  if (parsed.error) return err(400, 'bad_request', parsed.error, env, req)
  const workerId = sanitizeText(parsed.value.worker_id, 64)
  if (!workerId) return err(400, 'bad_request', 'worker_id is required.', env, req)
  // Lightweight worker presence stamp (fails silently if optional 0002 column is absent).
  await env.JOBS_DB
    .prepare('UPDATE storage_budget SET worker_last_seen_at = ? WHERE id = 1')
    .bind(now)
    .run()
    .catch(() => {})

  let candidate
  if (auth.scope === 'global') {
    candidate = await env.JOBS_DB
      .prepare(
        `SELECT id, attempts FROM jobs
         WHERE state = 'queued' AND expires_at > ? AND attempts < max_attempts
         ORDER BY created_at ASC LIMIT 1`
      )
      .bind(now)
      .first()
  } else {
    const placeholders = auth.owners.map(() => '?').join(', ')
    candidate = await env.JOBS_DB
      .prepare(
        `SELECT id, attempts FROM jobs
         WHERE state = 'queued' AND expires_at > ? AND attempts < max_attempts AND owner IN (${placeholders})
         ORDER BY created_at ASC LIMIT 1`
      )
      .bind(now, ...auth.owners)
      .first()
  }
  if (!candidate) return json(200, { job: null }, env, req)

  const leaseToken = randomHex(32)
  const leaseTokenHash = await sha256Text(leaseToken)
  const leaseExpiresAt = Math.min(now + LIMITS.LEASE_MS, Number.MAX_SAFE_INTEGER)

  const update = await env.JOBS_DB
    .prepare(
      `UPDATE jobs
       SET state = 'leased', stage = 'ingesting', worker_id = ?,
           lease_token_hash = ?, lease_expires_at = ?,
           attempts = attempts + 1, updated_at = ?
       WHERE id = ? AND state = 'queued' AND attempts = ? AND expires_at > ?`
    )
    .bind(workerId, leaseTokenHash, leaseExpiresAt, now, candidate.id, candidate.attempts, now)
    .run()

  if ((update?.meta?.changes ?? 0) !== 1) return json(200, { job: null }, env, req)
  const claimed = await env.JOBS_DB.prepare('SELECT * FROM jobs WHERE id = ?').bind(candidate.id).first()
  return json(200, { job: publicJob(claimed), lease_token: leaseToken }, env, req)
}

async function handleWorkerComplete(req, env, auth, jobId, now) {
  const parsed = await readJsonBody(req)
  if (parsed.error) return err(400, 'bad_request', parsed.error, env, req)
  const { lease_token: leaseToken, attempt, report_size: reportSize, report_sha256: reportSha, chunk_count: chunkCount } = parsed.value

  const lease = await verifyWorkerLease(env.JOBS_DB, auth, jobId, leaseToken, attempt, now, env, req)
  if (lease.error) return lease.error
  const job = lease.job

  if (!Number.isInteger(reportSize) || reportSize < 1 || reportSize > LIMITS.MAX_REPORT_BYTES) {
    return err(400, 'oversize_report', `report_size must be between 1 and ${LIMITS.MAX_REPORT_BYTES}.`, env, req)
  }
  if (typeof reportSha !== 'string' || !HEX64.test(reportSha)) {
    return err(400, 'bad_request', 'report_sha256 must be 64 lowercase hex characters.', env, req)
  }
  const wantChunks = expectedChunkCount(reportSize)
  if (chunkCount !== wantChunks) {
    return err(400, 'bad_chunk_count', `Expected ${wantChunks} report chunks.`, env, req)
  }

  const merged = new Uint8Array(reportSize)
  let off = 0
  for (let i = 0; i < wantChunks; i++) {
    const row = await env.JOBS_DB
      .prepare('SELECT size_bytes, sha256, data FROM report_chunks WHERE job_id = ? AND attempt = ? AND chunk_index = ?')
      .bind(jobId, attempt, i)
      .first()
    if (!row) return err(422, 'report_invalid', `Missing report chunk ${i}.`, env, req)
    const bytes = toBytes(row.data)
    const wantLen = expectedChunkLength(reportSize, i)
    if (bytes.byteLength !== wantLen || row.size_bytes !== wantLen) {
      return err(422, 'report_invalid', `Report chunk ${i} size mismatch.`, env, req)
    }
    if ((await sha256Bytes(bytes)) !== row.sha256) {
      return err(422, 'report_invalid', `Report chunk ${i} hash mismatch.`, env, req)
    }
    merged.set(bytes, off)
    off += bytes.byteLength
  }
  const extraChunks = await env.JOBS_DB
    .prepare('SELECT COUNT(*) AS n FROM report_chunks WHERE job_id = ? AND attempt = ?')
    .bind(jobId, attempt)
    .first()
  if ((extraChunks?.n ?? 0) !== wantChunks) {
    return err(422, 'report_invalid', 'Unexpected report chunk count.', env, req)
  }

  const actualSha = await sha256Bytes(merged)
  if (actualSha !== reportSha) {
    return err(422, 'hash_mismatch', 'Report SHA-256 mismatch.', env, req)
  }

  let reportObj
  try {
    reportObj = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(merged))
  } catch {
    return err(422, 'report_invalid', 'Report is not valid UTF-8 JSON.', env, req)
  }
  const schemaErr = validateReviewReport(reportObj, job)
  if (schemaErr) return err(422, 'report_invalid', schemaErr, env, req)

  // Atomic budget charge + fencing check + completion + PDF cleanup + prior-attempt chunk cleanup.
  const activeFence = `id = ? AND state IN ('leased', 'running') AND lease_token_hash = ? AND attempts = ? AND lease_expires_at > ? AND expires_at > ?`
  const fenceArgs = [jobId, lease.leaseTokenHash, attempt, now, now]
  const results = await env.JOBS_DB.batch([
    env.JOBS_DB
      .prepare(
        `UPDATE storage_budget
         SET used_report_bytes = used_report_bytes + ?,
             active_pdf_bytes = MAX(0, active_pdf_bytes - COALESCE((
               SELECT reserved_pdf_bytes FROM jobs WHERE ${activeFence}
             ), 0)),
             active_pdf_jobs = MAX(0, active_pdf_jobs - CASE WHEN EXISTS (
               SELECT 1 FROM jobs WHERE ${activeFence}
             ) THEN 1 ELSE 0 END),
             updated_at = ?
         WHERE id = 1
           AND used_report_bytes + ? <= max_report_bytes
           AND EXISTS (SELECT 1 FROM jobs WHERE ${activeFence})`
      )
      .bind(reportSize, ...fenceArgs, ...fenceArgs, now, reportSize, ...fenceArgs),
    env.JOBS_DB
      .prepare(
        `UPDATE jobs
         SET state = 'completed', stage = 'completed', reserved_pdf_bytes = 0,
             lease_token_hash = NULL, lease_expires_at = NULL,
             report_size = ?, report_sha256 = ?, report_chunks = ?, report_bytes_charged = ?,
             error_code = NULL, error_message = NULL, completed_at = ?, updated_at = ?
         WHERE changes() = 1 AND ${activeFence}`
      )
      .bind(reportSize, reportSha, wantChunks, reportSize, now, now, ...fenceArgs),
    env.JOBS_DB
      .prepare(
        `DELETE FROM pdf_chunks
         WHERE job_id = ?
           AND EXISTS (SELECT 1 FROM jobs WHERE id = ? AND state = 'completed' AND attempts = ? AND report_sha256 = ?)`
      )
      .bind(jobId, jobId, attempt, reportSha),
    env.JOBS_DB
      .prepare(
        `DELETE FROM report_chunks
         WHERE job_id = ? AND attempt <> ?
           AND EXISTS (SELECT 1 FROM jobs WHERE id = ? AND state = 'completed' AND attempts = ? AND report_sha256 = ?)`
      )
      .bind(jobId, attempt, jobId, attempt, reportSha),
  ])

  if ((results[1]?.meta?.changes ?? 0) !== 1) {
    const current = await env.JOBS_DB
      .prepare('SELECT state, attempts, lease_token_hash, lease_expires_at, expires_at FROM jobs WHERE id = ?')
      .bind(jobId)
      .first()
    const stillOurs =
      current &&
      ['leased', 'running'].includes(current.state) &&
      current.attempts === attempt &&
      current.lease_token_hash === lease.leaseTokenHash &&
      current.lease_expires_at > now &&
      current.expires_at > now
    if (stillOurs) {
      const budget = await env.JOBS_DB
        .prepare('SELECT used_report_bytes, max_report_bytes FROM storage_budget WHERE id = 1')
        .first()
      if (budget && budget.used_report_bytes + reportSize > budget.max_report_bytes) {
        return err(507, 'report_storage_full', 'Report storage budget is full. Delete old reports and retry.', env, req)
      }
    }
    return err(409, 'stale_lease', 'Lease is no longer active.', env, req)
  }

  const completed = await env.JOBS_DB.prepare('SELECT * FROM jobs WHERE id = ?').bind(jobId).first()
  return json(200, { job: publicJob(completed) }, env, req)
}

async function handleWorkerFail(req, env, auth, jobId, now) {
  const parsed = await readJsonBody(req)
  if (parsed.error) return err(400, 'bad_request', parsed.error, env, req)
  const { lease_token: leaseToken, attempt, error_code: rawCode, error_message: rawMsg, retryable } = parsed.value

  const lease = await verifyWorkerLease(env.JOBS_DB, auth, jobId, leaseToken, attempt, now, env, req)
  if (lease.error) return lease.error
  const job = lease.job

  const code = SAFE_ERROR_CODES.has(rawCode) ? rawCode : 'runner_error'
  const message = sanitizeText(rawMsg, 240) || 'Job processing failed.'
  const willRetry = retryable === true && job.attempts < job.max_attempts && job.expires_at > now

  if (willRetry) {
    // Transition job FIRST, then delete this attempt's report_chunks ONLY if the UPDATE succeeded.
    const res = await env.JOBS_DB.batch([
      env.JOBS_DB
        .prepare(
          `UPDATE jobs
           SET state = 'queued', stage = NULL, worker_id = NULL,
               lease_token_hash = NULL, lease_expires_at = NULL,
               error_code = ?, error_message = ?, updated_at = ?
           WHERE id = ? AND state IN ('leased', 'running')
             AND lease_token_hash = ? AND attempts = ? AND lease_expires_at > ? AND expires_at > ?`
        )
        .bind(code, message, now, jobId, lease.leaseTokenHash, attempt, now, now),
      env.JOBS_DB
        .prepare(
          `DELETE FROM report_chunks
           WHERE changes() = 1 AND job_id = ? AND attempt = ?
             AND EXISTS (SELECT 1 FROM jobs WHERE id = ? AND state = 'queued' AND attempts = ?)`
        )
        .bind(jobId, attempt, jobId, attempt),
    ])
    if ((res[0]?.meta?.changes ?? 0) !== 1) {
      return err(409, 'stale_lease', 'Lease is no longer active.', env, req)
    }
  } else {
    const fenced = await terminateActiveJob(
      env.JOBS_DB, jobId, 'failed', code, message, now,
      {
        states: ['leased', 'running'],
        extraWhere: ' AND lease_token_hash = ? AND attempts = ? AND lease_expires_at > ?',
        extraArgs: [lease.leaseTokenHash, attempt, now],
      }
    )
    if (!fenced) return err(409, 'stale_lease', 'Lease is no longer active.', env, req)
  }
  const updated = await env.JOBS_DB.prepare('SELECT * FROM jobs WHERE id = ?').bind(jobId).first()
  return json(200, { job: publicJob(updated), retried: willRetry }, env, req)
}

export async function handleRequest(req, env, now = Date.now()) {
  try {
    const url = new URL(req.url)
    const path = url.pathname
    const method = req.method

    if (method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: { ...BASE_HEADERS, ...corsHeaders(env, req) } })
    }
    if (method === 'GET' && path === '/v1/health') {
      return json(200, { ok: true, version: 1, mode: 'd1-only' }, env, req)
    }
    if (!path.startsWith('/v1/')) {
      return err(404, 'not_found', 'Endpoint not found.', env, req)
    }
    if (!env?.JOBS_DB) {
      return err(503, 'db_unavailable', 'Job database binding is unavailable.', env, req)
    }

    const auth = await authenticate(req, env)
    if (!auth.ok) return err(auth.status, auth.code, auth.message, env, req)

    // --- Worker routes ---
    if (path.startsWith('/v1/worker/')) {
      if (auth.role !== 'worker') return err(403, 'forbidden', 'Worker role required.', env, req)

      if (method === 'POST' && path === '/v1/worker/claim') {
        return await handleWorkerClaim(req, env, auth, now)
      }
      const hb = path.match(/^\/v1\/worker\/jobs\/([^/]+)\/heartbeat$/)
      if (method === 'POST' && hb && ID_RE.test(hb[1])) {
        const parsed = await readJsonBody(req)
        if (parsed.error) return err(400, 'bad_request', parsed.error, env, req)
        const lease = await verifyWorkerLease(env.JOBS_DB, auth, hb[1], parsed.value.lease_token, parsed.value.attempt, now, env, req)
        if (lease.error) return lease.error
        const stage = SAFE_STAGE.has(parsed.value.stage) ? parsed.value.stage : lease.job.stage
        const nextExpiry = Math.min(now + LIMITS.LEASE_MS, lease.job.expires_at)
        const hbUpd = await env.JOBS_DB
          .prepare(
            `UPDATE jobs SET state = 'running', stage = ?, lease_expires_at = ?, updated_at = ?
             WHERE id = ? AND lease_token_hash = ? AND attempts = ?
               AND state IN ('leased', 'running') AND lease_expires_at > ? AND expires_at > ?`
          )
          .bind(stage, nextExpiry, now, hb[1], lease.leaseTokenHash, parsed.value.attempt, now, now)
          .run()
        if ((hbUpd?.meta?.changes ?? 0) !== 1) {
          return err(409, 'stale_lease', 'Lease is no longer active.', env, req)
        }
        await env.JOBS_DB
          .prepare('UPDATE storage_budget SET worker_last_seen_at = ? WHERE id = 1')
          .bind(now)
          .run()
          .catch(() => {})
        const updated = await env.JOBS_DB.prepare('SELECT * FROM jobs WHERE id = ?').bind(hb[1]).first()
        return json(200, { job: publicJob(updated) }, env, req)
      }
      const dl = path.match(/^\/v1\/worker\/jobs\/([^/]+)\/files\/(rule|policy)\/(\d+)$/)
      if (method === 'GET' && dl && ID_RE.test(dl[1])) {
        const leaseToken = (req.headers.get('X-Lease-Token') || '').trim()
        const attempt = Number(req.headers.get('X-Job-Attempt'))
        const lease = await verifyWorkerLease(env.JOBS_DB, auth, dl[1], leaseToken, attempt, now, env, req)
        if (lease.error) return lease.error
        const chunkIdx = Number(dl[3])
        const row = await env.JOBS_DB
          .prepare('SELECT size_bytes, sha256, data FROM pdf_chunks WHERE job_id = ? AND side = ? AND chunk_index = ?')
          .bind(dl[1], dl[2], chunkIdx)
          .first()
        if (!row) return err(404, 'not_found', 'PDF chunk not found.', env, req)
        return new Response(toBytes(row.data), {
          status: 200,
          headers: {
            'Content-Type': 'application/octet-stream',
            'X-Chunk-Sha256': row.sha256,
            ...BASE_HEADERS,
          },
        })
      }
      const rptPut = path.match(/^\/v1\/worker\/jobs\/([^/]+)\/report\/(\d+)$/)
      if (method === 'PUT' && rptPut && ID_RE.test(rptPut[1])) {
        const leaseToken = (req.headers.get('X-Lease-Token') || '').trim()
        const attempt = Number(req.headers.get('X-Job-Attempt'))
        const lease = await verifyWorkerLease(env.JOBS_DB, auth, rptPut[1], leaseToken, attempt, now, env, req)
        if (lease.error) return lease.error
        const chunkIdx = Number(rptPut[2])
        if (!Number.isInteger(chunkIdx) || chunkIdx < 0 || chunkIdx >= expectedChunkCount(LIMITS.MAX_REPORT_BYTES)) {
          return err(400, 'bad_chunk_index', 'Report chunk index out of range.', env, req)
        }
        const read = await readBinaryBody(req, LIMITS.CHUNK_BYTES)
        if (read.error) return err(400, 'bad_chunk', read.error, env, req)
        const bytes = read.bytes
        const chunkSha = await sha256Bytes(bytes)
        const declared = req.headers.get('X-Chunk-Sha256')
        if (declared && declared !== chunkSha) {
          return err(400, 'hash_mismatch', 'Report chunk SHA-256 mismatch.', env, req)
        }
        const existing = await env.JOBS_DB
          .prepare('SELECT size_bytes, sha256 FROM report_chunks WHERE job_id = ? AND attempt = ? AND chunk_index = ?')
          .bind(rptPut[1], attempt, chunkIdx)
          .first()
        if (existing) {
          if (existing.size_bytes === bytes.byteLength && existing.sha256 === chunkSha) {
            return json(200, { ok: true, idempotent_replay: true, chunk_index: chunkIdx, sha256: chunkSha }, env, req)
          }
          return err(409, 'chunk_conflict', 'Report chunk already uploaded with different content.', env, req)
        }
        const ins = await env.JOBS_DB
          .prepare(
            `INSERT INTO report_chunks (job_id, attempt, chunk_index, size_bytes, sha256, data, created_at)
             SELECT ?, ?, ?, ?, ?, ?, ?
             WHERE EXISTS (
               SELECT 1 FROM jobs
               WHERE id = ? AND state IN ('leased', 'running')
                 AND lease_token_hash = ? AND attempts = ?
                 AND lease_expires_at > ? AND expires_at > ?
             )`
          )
          .bind(
            rptPut[1], attempt, chunkIdx, bytes.byteLength, chunkSha, bytes, now,
            rptPut[1], lease.leaseTokenHash, attempt, now, now
          )
          .run()
        if ((ins?.meta?.changes ?? 0) !== 1) {
          return err(409, 'stale_lease', 'Lease is no longer active.', env, req)
        }
        return json(200, { ok: true, chunk_index: chunkIdx, size_bytes: bytes.byteLength, sha256: chunkSha }, env, req)
      }
      const comp = path.match(/^\/v1\/worker\/jobs\/([^/]+)\/complete$/)
      if (method === 'POST' && comp && ID_RE.test(comp[1])) {
        return await handleWorkerComplete(req, env, auth, comp[1], now)
      }
      const fail = path.match(/^\/v1\/worker\/jobs\/([^/]+)\/fail$/)
      if (method === 'POST' && fail && ID_RE.test(fail[1])) {
        return await handleWorkerFail(req, env, auth, fail[1], now)
      }
      return err(404, 'not_found', 'Worker endpoint not found.', env, req)
    }

    // --- Client routes ---
    if (auth.role !== 'client') return err(403, 'forbidden', 'Client role required.', env, req)

    if (method === 'POST' && path === '/v1/jobs') {
      return await handleCreateJob(req, env, auth, now)
    }
    if (method === 'GET' && path === '/v1/jobs') {
      await runCleanup(env, now)
      const limit = Math.min(50, Math.max(1, Number(url.searchParams.get('limit') || 20) || 20))
      const rows = await env.JOBS_DB
        .prepare('SELECT * FROM jobs WHERE owner = ? ORDER BY created_at DESC LIMIT ?')
        .bind(auth.owner, limit)
        .all()
      let worker = { online: false, last_seen_at: null }
      try {
        const seen = await env.JOBS_DB
          .prepare('SELECT worker_last_seen_at FROM storage_budget WHERE id = 1')
          .first()
        const ts = seen?.worker_last_seen_at ?? null
        worker = { online: typeof ts === 'number' && now - ts < 35_000, last_seen_at: ts }
      } catch {
        // Optional 0002_worker_presence column not migrated yet.
      }
      return json(200, { jobs: (rows.results || []).map(publicJob), worker }, env, req)
    }
    const up = path.match(/^\/v1\/jobs\/([^/]+)\/files\/(rule|policy)\/(\d+)$/)
    if (method === 'PUT' && up && ID_RE.test(up[1])) {
      return await handleUploadPdfChunk(req, env, auth, up[1], up[2], Number(up[3]), now)
    }
    const fin = path.match(/^\/v1\/jobs\/([^/]+)\/finalize$/)
    if (method === 'POST' && fin && ID_RE.test(fin[1])) {
      return await handleFinalizeJob(req, env, auth, fin[1], now)
    }
    const rpt = path.match(/^\/v1\/jobs\/([^/]+)\/report$/)
    if (method === 'GET' && rpt && ID_RE.test(rpt[1])) {
      return await handleGetReport(env, req, auth, rpt[1])
    }
    const single = path.match(/^\/v1\/jobs\/([^/]+)$/)
    if (single && ID_RE.test(single[1])) {
      if (method === 'GET') {
        await runCleanup(env, now)
        const job = await env.JOBS_DB
          .prepare('SELECT * FROM jobs WHERE id = ? AND owner = ?')
          .bind(single[1], auth.owner)
          .first()
        if (!job) return err(404, 'not_found', 'Job not found.', env, req)
        return json(200, { job: publicJob(job) }, env, req)
      }
      if (method === 'DELETE') {
        return await handleDeleteJob(env, req, auth, single[1], now)
      }
    }
    return err(404, 'not_found', 'Endpoint not found.', env, req)
  } catch {
    // Fail closed with safe error envelope; never leak stack traces, SQL, or tokens.
    return err(500, 'internal_error', 'Unexpected server error.', env, req)
  }
}

export default {
  fetch(req, env) {
    return handleRequest(req, env)
  },
  scheduled(_event, env, ctx) {
    ctx.waitUntil(runCleanup(env))
  },
}
