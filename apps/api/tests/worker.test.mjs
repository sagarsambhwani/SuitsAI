import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { DatabaseSync } from 'node:sqlite'
import { createHash } from 'node:crypto'
import { handleRequest, runCleanup, validateReviewReport, createDigestRunner, LIMITS } from '../src/worker.mjs'

const MIGRATION = readFileSync(new URL('../migrations/0001_jobs.sql', import.meta.url), 'utf8')
const CLIENT_A = 'client-a-secret-token-0000000001'
const CLIENT_B = 'client-b-secret-token-0000000002'
const WORKER_T = 'worker-secret-token-000000000003'
const WORKER_SCOPED_A = 'worker-scoped-a-token-0000000004'
const WORKER_UNSCOPED = 'worker-unscoped-token-0000000005'
const sha = (buf) => createHash('sha256').update(buf).digest('hex')

function makeEnv(overrides = {}) {
  const raw = new DatabaseSync(':memory:')
  raw.exec('PRAGMA foreign_keys = ON;')
  raw.exec(MIGRATION)

  const runStmt = (sql, params) => {
    const stmt = raw.prepare(sql)
    const info = stmt.run(...params)
    return { success: true, meta: { changes: Number(info.changes) } }
  }
  const makePrepared = (sql, params = []) => ({
    bind(...args) {
      return makePrepared(sql, args)
    },
    async first() {
      return raw.prepare(sql).get(...params) ?? null
    },
    async all() {
      return { success: true, results: raw.prepare(sql).all(...params) }
    },
    async run() {
      return runStmt(sql, params)
    },
  })
  const db = {
    prepare: (sql) => makePrepared(sql),
    async batch(stmts) {
      raw.exec('BEGIN IMMEDIATE;')
      try {
        const out = []
        for (const s of stmts) out.push(await s.run())
        raw.exec('COMMIT;')
        return out
      } catch (e) {
        raw.exec('ROLLBACK;')
        throw e
      }
    },
  }

  const tokens = {
    [sha(CLIENT_A)]: { owner: 'owner-a', role: 'client' },
    [sha(CLIENT_B)]: { owner: 'owner-b', role: 'client' },
    [sha(WORKER_T)]: { owner: 'laptop', role: 'worker', scope: 'global' },
    [sha(WORKER_SCOPED_A)]: { owner: 'laptop-a', role: 'worker', owners: ['owner-a'] },
    [sha(WORKER_UNSCOPED)]: { owner: 'laptop-bad', role: 'worker' },
  }
  return {
    raw,
    env: {
      JOBS_DB: db,
      AUTH_TOKENS_SHA256_JSON: JSON.stringify(tokens),
      ...overrides,
    },
  }
}

function makePdf(seed, size = 1024) {
  const buf = Buffer.alloc(size, seed.charCodeAt(0))
  Buffer.from('%PDF-1.7\n').copy(buf, 0)
  return buf
}

function makeReport(ruleSha, policySha, extra = {}) {
  const ext = (src, pages = 1) => ({
    source: src,
    status: 'unreviewed_candidates',
    pages,
    covered_pages: pages,
    unseen_by_page: Array(pages).fill(0),
    available: 1,
    selected: 1,
    skipped: 0,
    invalid: [],
    empty: [],
    rejected: [],
    duplicates: 0,
    disagreements: 0,
    sites: [],
  })
  return {
    review_required: true,
    rule: ext(ruleSha),
    policy: ext(policySha),
    uncovered: [],
    findings: [
      {
        page: 1,
        input: 'k',
        status: 'gap',
        proposed: 'gap',
        reason: 'Different deadline.',
        draft: 'Refund within 7 days.',
        flags: [],
        links: { rule: [], policy: [] },
        quotes: { rule: null, policy: null },
      },
    ],
    comparisons: [],
    ...extra,
  }
}

async function req(env, method, path, { token, body, headers = {}, now = 1_700_000_000_000 } = {}) {
  const hdrs = { ...headers }
  if (token) hdrs.Authorization = `Bearer ${token}`
  let payload = body
  if (body && !(body instanceof Uint8Array) && !Buffer.isBuffer(body) && typeof body !== 'string') {
    hdrs['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  const r = new Request(`https://api.example.test${path}`, { method, headers: hdrs, body: payload })
  return handleRequest(r, env, now)
}

async function uploadFullJob(env, ruleBuf, policyBuf, { token = CLIENT_A, now = 1_700_000_000_000, idem } = {}) {
  const headers = idem ? { 'Idempotency-Key': idem } : {}
  const create = await req(env, 'POST', '/v1/jobs', {
    token,
    now,
    headers,
    body: {
      title: 'Test pair',
      approved_public_only: true,
      rule: { size_bytes: ruleBuf.length, sha256: sha(ruleBuf) },
      policy: { size_bytes: policyBuf.length, sha256: sha(policyBuf) },
    },
  })
  assert.equal(create.status, 201)
  const { job } = await create.json()
  for (const [side, buf] of [['rule', ruleBuf], ['policy', policyBuf]]) {
    const count = Math.ceil(buf.length / LIMITS.CHUNK_BYTES)
    for (let i = 0; i < count; i++) {
      const part = buf.subarray(i * LIMITS.CHUNK_BYTES, (i + 1) * LIMITS.CHUNK_BYTES)
      const up = await req(env, 'PUT', `/v1/jobs/${job.id}/files/${side}/${i}`, {
        token,
        now,
        body: part,
        headers: { 'Content-Type': 'application/octet-stream', 'X-Chunk-Sha256': sha(part) },
      })
      assert.equal(up.status, 200)
    }
  }
  const fin = await req(env, 'POST', `/v1/jobs/${job.id}/finalize`, { token, now })
  assert.equal(fin.status, 200)
  return (await fin.json()).job
}

async function uploadReportChunks(env, jobId, attempt, leaseToken, reportBuf, now) {
  const count = Math.ceil(reportBuf.length / LIMITS.CHUNK_BYTES)
  for (let i = 0; i < count; i++) {
    const part = reportBuf.subarray(i * LIMITS.CHUNK_BYTES, (i + 1) * LIMITS.CHUNK_BYTES)
    const r = await req(env, 'PUT', `/v1/worker/jobs/${jobId}/report/${i}`, {
      token: WORKER_T,
      now,
      body: part,
      headers: {
        'Content-Type': 'application/octet-stream',
        'X-Lease-Token': leaseToken,
        'X-Job-Attempt': String(attempt),
        'X-Chunk-Sha256': sha(part),
      },
    })
    assert.equal(r.status, 200)
  }
  return count
}

test('auth fails closed and enforces role and owner isolation', async () => {
  const { env } = makeEnv()
  assert.equal((await req(env, 'GET', '/v1/health')).status, 200)
  assert.equal((await req(env, 'GET', '/v1/jobs')).status, 401)
  assert.equal((await req(env, 'GET', '/v1/jobs', { token: 'wrong-token-000000000000' })).status, 401)
  assert.equal((await req({ ...env, AUTH_TOKENS_SHA256_JSON: '' }, 'GET', '/v1/jobs', { token: CLIENT_A })).status, 503)
  assert.equal((await req(env, 'POST', '/v1/worker/claim', { token: CLIENT_A, body: { worker_id: 'x' } })).status, 403)
  assert.equal((await req(env, 'GET', '/v1/jobs', { token: WORKER_T })).status, 403)

  const job = await uploadFullJob(env, makePdf('A'), makePdf('B'))
  assert.equal((await req(env, 'GET', `/v1/jobs/${job.id}`, { token: CLIENT_B })).status, 404)
  assert.equal((await req(env, 'DELETE', `/v1/jobs/${job.id}`, { token: CLIENT_B })).status, 404)
  assert.equal((await req(env, 'GET', `/v1/jobs/${job.id}/report`, { token: CLIENT_B })).status, 404)
  assert.equal((await (await req(env, 'GET', '/v1/jobs', { token: CLIENT_B })).json()).jobs.length, 0)
})

test('full 8 MB synthetic PDF round-trip, chunked report, and immediate PDF cleanup', async () => {
  const { env, raw } = makeEnv()
  const t0 = 1_700_000_000_000
  const rule = makePdf('R', LIMITS.MAX_PDF_BYTES)
  const policy = makePdf('P', 2_000_000)
  const job = await uploadFullJob(env, rule, policy, { now: t0 })
  assert.equal(job.state, 'queued')
  assert.equal(job.rule.chunk_count, 16)

  const claimRes = await req(env, 'POST', '/v1/worker/claim', {
    token: WORKER_T,
    now: t0 + 1000,
    body: { worker_id: 'laptop-1' },
  })
  assert.equal(claimRes.status, 200)
  const { job: claimed, lease_token: leaseToken } = await claimRes.json()
  assert.equal(claimed.state, 'leased')
  assert.equal(claimed.attempts, 1)

  // Worker downloads all 16 chunks of the 8 MB rule PDF and verifies byte identity.
  const dlParts = []
  for (let i = 0; i < claimed.rule.chunk_count; i++) {
    const dl = await req(env, 'GET', `/v1/worker/jobs/${claimed.id}/files/rule/${i}`, {
      token: WORKER_T,
      now: t0 + 2000,
      headers: { 'X-Lease-Token': leaseToken, 'X-Job-Attempt': '1' },
    })
    assert.equal(dl.status, 200)
    dlParts.push(new Uint8Array(await dl.arrayBuffer()))
  }
  assert.equal(sha(Buffer.concat(dlParts)), sha(rule))

  // Multi-chunk report (> 512 KiB).
  const reportObj = makeReport(sha(rule), sha(policy), { padding: 'x'.repeat(700_000) })
  const reportBuf = Buffer.from(JSON.stringify(reportObj), 'utf8')
  assert.ok(reportBuf.length > LIMITS.CHUNK_BYTES)
  const chunkCount = await uploadReportChunks(env, claimed.id, 1, leaseToken, reportBuf, t0 + 3000)
  assert.equal(chunkCount, 2)

  const comp = await req(env, 'POST', `/v1/worker/jobs/${claimed.id}/complete`, {
    token: WORKER_T,
    now: t0 + 4000,
    body: { lease_token: leaseToken, attempt: 1, report_size: reportBuf.length, report_sha256: sha(reportBuf), chunk_count: chunkCount },
  })
  assert.equal(comp.status, 200)
  assert.equal((await comp.json()).job.state, 'completed')

  // PDF chunks deleted, PDF budget released, report budget charged.
  assert.equal(raw.prepare('SELECT COUNT(*) AS n FROM pdf_chunks WHERE job_id = ?').get(claimed.id).n, 0)
  const budget = raw.prepare('SELECT * FROM storage_budget WHERE id = 1').get()
  assert.equal(budget.active_pdf_bytes, 0)
  assert.equal(budget.active_pdf_jobs, 0)
  assert.equal(budget.used_report_bytes, reportBuf.length)

  // Client fetches exact report.
  const rpt = await req(env, 'GET', `/v1/jobs/${claimed.id}/report`, { token: CLIENT_A, now: t0 + 5000 })
  assert.equal(rpt.status, 200)
  assert.equal(rpt.headers.get('X-Report-Sha256'), sha(reportBuf))
  assert.equal(sha(Buffer.from(await rpt.arrayBuffer())), sha(reportBuf))
})

test('validates caps, duplicate sources, magic bytes, hashes, and idempotency', async () => {
  const { env } = makeEnv()
  const badPublic = await req(env, 'POST', '/v1/jobs', {
    token: CLIENT_A,
    body: {
      approved_public_only: false,
      rule: { size_bytes: 100, sha256: sha('a') },
      policy: { size_bytes: 100, sha256: sha('b') },
    },
  })
  assert.equal(badPublic.status, 400)

  const oversize = await req(env, 'POST', '/v1/jobs', {
    token: CLIENT_A,
    body: {
      approved_public_only: true,
      rule: { size_bytes: LIMITS.MAX_PDF_BYTES + 1, sha256: sha('a') },
      policy: { size_bytes: 100, sha256: sha('b') },
    },
  })
  assert.equal(oversize.status, 400)

  const dupSrc = await req(env, 'POST', '/v1/jobs', {
    token: CLIENT_A,
    body: {
      approved_public_only: true,
      rule: { size_bytes: 100, sha256: sha('same') },
      policy: { size_bytes: 100, sha256: sha('same') },
    },
  })
  assert.equal(dupSrc.status, 400)

  // Idempotent create returns existing job without double-reserving budget.
  const rule = makePdf('1', 500)
  const policy = makePdf('2', 500)
  const c1 = await req(env, 'POST', '/v1/jobs', {
    token: CLIENT_A,
    headers: { 'Idempotency-Key': 'idem-1' },
    body: { approved_public_only: true, rule: { size_bytes: 500, sha256: sha(rule) }, policy: { size_bytes: 500, sha256: sha(policy) } },
  })
  const c2 = await req(env, 'POST', '/v1/jobs', {
    token: CLIENT_A,
    headers: { 'Idempotency-Key': 'idem-1' },
    body: { approved_public_only: true, rule: { size_bytes: 500, sha256: sha(rule) }, policy: { size_bytes: 500, sha256: sha(policy) } },
  })
  assert.equal(c1.status, 201)
  assert.equal(c2.status, 200)
  const j1 = (await c1.json()).job
  assert.equal(j1.id, (await c2.json()).job.id)

  // Reject bad magic signature.
  const notPdf = Buffer.alloc(500, 0x41)
  assert.equal((await req(env, 'PUT', `/v1/jobs/${j1.id}/files/rule/0`, { token: CLIENT_A, body: notPdf })).status, 400)

  // Valid upload, then identical replay = 200, conflicting replay = 409.
  assert.equal((await req(env, 'PUT', `/v1/jobs/${j1.id}/files/rule/0`, { token: CLIENT_A, body: rule })).status, 200)
  assert.equal((await req(env, 'PUT', `/v1/jobs/${j1.id}/files/rule/0`, { token: CLIENT_A, body: rule })).status, 200)
  const alt = makePdf('9', 500)
  assert.equal((await req(env, 'PUT', `/v1/jobs/${j1.id}/files/rule/0`, { token: CLIENT_A, body: alt })).status, 409)

  // Finalize with missing policy chunk fails closed (422).
  assert.equal((await req(env, 'POST', `/v1/jobs/${j1.id}/finalize`, { token: CLIENT_A })).status, 422)

  // Wrong policy hash fails finalize.
  const wrongPolicy = makePdf('8', 500)
  assert.equal((await req(env, 'PUT', `/v1/jobs/${j1.id}/files/policy/0`, { token: CLIENT_A, body: wrongPolicy })).status, 200)
  assert.equal((await req(env, 'POST', `/v1/jobs/${j1.id}/finalize`, { token: CLIENT_A })).status, 422)
})

test('atomic capacity reservation blocks 16th full-sized job and separate report budget blocks completion', async () => {
  const { env, raw } = makeEnv()
  const ids = []
  for (let i = 0; i < 15; i++) {
    const r = await req(env, 'POST', '/v1/jobs', {
      token: CLIENT_A,
      body: {
        approved_public_only: true,
        rule: { size_bytes: LIMITS.MAX_PDF_BYTES, sha256: sha(`r-${i}`) },
        policy: { size_bytes: LIMITS.MAX_PDF_BYTES, sha256: sha(`p-${i}`) },
      },
    })
    assert.equal(r.status, 201)
    ids.push((await r.json()).job.id)
  }
  const full = await req(env, 'POST', '/v1/jobs', {
    token: CLIENT_A,
    body: {
      approved_public_only: true,
      rule: { size_bytes: LIMITS.MAX_PDF_BYTES, sha256: sha('r-15') },
      policy: { size_bytes: LIMITS.MAX_PDF_BYTES, sha256: sha('p-15') },
    },
  })
  assert.equal(full.status, 507)

  // Delete one frees capacity atomically.
  assert.equal((await req(env, 'DELETE', `/v1/jobs/${ids[0]}`, { token: CLIENT_A })).status, 200)
  const retry = await req(env, 'POST', '/v1/jobs', {
    token: CLIENT_A,
    body: {
      approved_public_only: true,
      rule: { size_bytes: LIMITS.MAX_PDF_BYTES, sha256: sha('r-15') },
      policy: { size_bytes: LIMITS.MAX_PDF_BYTES, sha256: sha('p-15') },
    },
  })
  assert.equal(retry.status, 201)

  // Separate report budget check.
  const { env: env2, raw: raw2 } = makeEnv()
  raw2.prepare('UPDATE storage_budget SET max_report_bytes = 50 WHERE id = 1').run()
  const rBuf = makePdf('R')
  const pBuf = makePdf('P')
  const job = await uploadFullJob(env2, rBuf, pBuf)
  const { lease_token: lt } = await (await req(env2, 'POST', '/v1/worker/claim', { token: WORKER_T, body: { worker_id: 'w' } })).json()
  const reportBuf = Buffer.from(JSON.stringify(makeReport(sha(rBuf), sha(pBuf))))
  const count = await uploadReportChunks(env2, job.id, 1, lt, reportBuf, 1_700_000_000_000)
  const comp = await req(env2, 'POST', `/v1/worker/jobs/${job.id}/complete`, {
    token: WORKER_T,
    body: { lease_token: lt, attempt: 1, report_size: reportBuf.length, report_sha256: sha(reportBuf), chunk_count: count },
  })
  assert.equal(comp.status, 507)
  assert.equal(raw2.prepare('SELECT state FROM jobs WHERE id = ?').get(job.id).state, 'leased')
})

test('lease expiry, stale worker fencing, max attempts, report schema check, and 72h offline cleanup', async () => {
  const { env, raw } = makeEnv()
  const t0 = 1_700_000_000_000
  const rBuf = makePdf('R')
  const pBuf = makePdf('P')
  const job = await uploadFullJob(env, rBuf, pBuf, { now: t0 })

  // Attempt 1 claims and writes a partial report chunk, then goes offline past lease expiry.
  const c1 = await (await req(env, 'POST', '/v1/worker/claim', { token: WORKER_T, now: t0, body: { worker_id: 'w1' } })).json()
  assert.equal(c1.job.attempts, 1)
  const junk = Buffer.from('partial')
  assert.equal((await req(env, 'PUT', `/v1/worker/jobs/${job.id}/report/0`, {
    token: WORKER_T, now: t0 + 1000, body: junk,
    headers: { 'X-Lease-Token': c1.lease_token, 'X-Job-Attempt': '1' },
  })).status, 200)

  // After lease expiry, worker 2 re-claims (attempt 2); stale worker 1 is fenced out.
  const t2 = t0 + LIMITS.LEASE_MS + 1000
  const c2 = await (await req(env, 'POST', '/v1/worker/claim', { token: WORKER_T, now: t2, body: { worker_id: 'w2' } })).json()
  assert.equal(c2.job.id, job.id)
  assert.equal(c2.job.attempts, 2)
  assert.equal((await req(env, 'POST', `/v1/worker/jobs/${job.id}/heartbeat`, {
    token: WORKER_T, now: t2 + 1000, body: { lease_token: c1.lease_token, attempt: 1, stage: 'comparing' },
  })).status, 409)
  assert.equal((await req(env, 'POST', `/v1/worker/jobs/${job.id}/fail`, {
    token: WORKER_T, now: t2 + 1000, body: { lease_token: c1.lease_token, attempt: 1, error_code: 'runner_error', error_message: 'stale', retryable: false },
  })).status, 409)
  // Attempt 1's partial report chunk was cleaned up.
  assert.equal(raw.prepare('SELECT COUNT(*) AS n FROM report_chunks WHERE job_id = ? AND attempt = 1').get(job.id).n, 0)

  // Reject invalid report schema (wrong source hash & non-gap draft).
  const badReport = Buffer.from(JSON.stringify(makeReport(sha('wrong'), sha(pBuf))))
  const badCount = await uploadReportChunks(env, job.id, 2, c2.lease_token, badReport, t2 + 2000)
  const badComp = await req(env, 'POST', `/v1/worker/jobs/${job.id}/complete`, {
    token: WORKER_T, now: t2 + 2000,
    body: { lease_token: c2.lease_token, attempt: 2, report_size: badReport.length, report_sha256: sha(badReport), chunk_count: badCount },
  })
  assert.equal(badComp.status, 422)

  // Exhaust remaining attempts via lease expiry -> failed + cleaned up.
  const t3 = t2 + LIMITS.LEASE_MS + 1000
  const c3 = await (await req(env, 'POST', '/v1/worker/claim', { token: WORKER_T, now: t3, body: { worker_id: 'w3' } })).json()
  assert.equal(c3.job.attempts, 3)
  await runCleanup(env, t3 + LIMITS.LEASE_MS + 1000)
  assert.equal(raw.prepare('SELECT state FROM jobs WHERE id = ?').get(job.id).state, 'failed')
  assert.equal(raw.prepare('SELECT active_pdf_bytes FROM storage_budget WHERE id = 1').get().active_pdf_bytes, 0)

  // Offline 72h TTL expiry cleans queued jobs and frees storage.
  const qJob = await uploadFullJob(env, makePdf('X'), makePdf('Y'), { now: t0 })
  await runCleanup(env, t0 + LIMITS.PDF_TTL_MS + 1)
  assert.equal(raw.prepare('SELECT state FROM jobs WHERE id = ?').get(qJob.id).state, 'expired')
  assert.equal(raw.prepare('SELECT COUNT(*) AS n FROM pdf_chunks WHERE job_id = ?').get(qJob.id).n, 0)
  assert.equal(raw.prepare('SELECT active_pdf_jobs FROM storage_budget WHERE id = 1').get().active_pdf_jobs, 0)
})

test('real Phase 28 export round-trips through worker and malformed nested fields fail', async () => {
  const examples = JSON.parse(readFileSync(new URL('../../web/public/examples.json', import.meta.url), 'utf8'))
  const sample = examples.runs.find((x) => x.id === 'local-2')
  assert.ok(sample)
  const { env } = makeEnv()
  const rule = makePdf('R', 512)
  const policy = makePdf('P', 512)
  const realReview = structuredClone(sample.review)
  realReview.rule.source = sha(rule)
  realReview.policy.source = sha(policy)

  const job = await uploadFullJob(env, rule, policy)
  assert.equal(validateReviewReport(realReview, { rule_sha256: sha(rule), policy_sha256: sha(policy) }), null)

  // Reject missing nested viewer fields.
  const mutations = [
    (r) => { delete r.findings[0].links },
    (r) => { delete r.findings[0].quotes },
    (r) => { r.findings[0].quotes.rule = { page: 0, start: 0, end: 1, text: 'x' } },
    (r) => { delete r.rule.duplicates },
    (r) => { r.comparisons[0].count = -1 },
    (r) => { r.rule.sites[0].disagreement = 'no' },
    (r) => { r.findings[0].status = 'aligned'; r.findings[0].draft = 'should be empty' },
  ]
  for (const mutate of mutations) {
    const broken = structuredClone(realReview)
    mutate(broken)
    assert.notEqual(validateReviewReport(broken, { rule_sha256: sha(rule), policy_sha256: sha(policy) }), null)
  }

  const { lease_token: lt } = await (await req(env, 'POST', '/v1/worker/claim', { token: WORKER_T, body: { worker_id: 'w' } })).json()
  const reportBuf = Buffer.from(JSON.stringify(realReview), 'utf8')
  const count = await uploadReportChunks(env, job.id, 1, lt, reportBuf, 1_700_000_000_000)
  const comp = await req(env, 'POST', `/v1/worker/jobs/${job.id}/complete`, {
    token: WORKER_T,
    body: { lease_token: lt, attempt: 1, report_size: reportBuf.length, report_sha256: sha(reportBuf), chunk_count: count },
  })
  assert.equal(comp.status, 200)
  const fetched = await (await req(env, 'GET', `/v1/jobs/${job.id}/report`, { token: CLIENT_A })).text()
  assert.deepEqual(JSON.parse(fetched), realReview)
})

test('late requests after completion cannot erase report chunks or corrupt budgets', async () => {
  const { env, raw } = makeEnv()
  const t0 = 1_700_000_000_000
  const rBuf = makePdf('R')
  const pBuf = makePdf('P')
  const job = await uploadFullJob(env, rBuf, pBuf, { now: t0 })
  const { lease_token: lt } = await (await req(env, 'POST', '/v1/worker/claim', { token: WORKER_T, now: t0, body: { worker_id: 'w1' } })).json()
  const reportBuf = Buffer.from(JSON.stringify(makeReport(sha(rBuf), sha(pBuf))), 'utf8')
  const count = await uploadReportChunks(env, job.id, 1, lt, reportBuf, t0 + 100)
  assert.equal((await req(env, 'POST', `/v1/worker/jobs/${job.id}/complete`, {
    token: WORKER_T, now: t0 + 200,
    body: { lease_token: lt, attempt: 1, report_size: reportBuf.length, report_sha256: sha(reportBuf), chunk_count: count },
  })).status, 200)

  // Late cleanup past lease and 72h TTL, late fail, late heartbeat, late report PUT, and late duplicate complete.
  await runCleanup(env, t0 + LIMITS.PDF_TTL_MS + 1000)
  assert.equal((await req(env, 'POST', `/v1/worker/jobs/${job.id}/heartbeat`, {
    token: WORKER_T, now: t0 + 300, body: { lease_token: lt, attempt: 1, stage: 'comparing' },
  })).status, 409)
  assert.equal((await req(env, 'POST', `/v1/worker/jobs/${job.id}/fail`, {
    token: WORKER_T, now: t0 + 300, body: { lease_token: lt, attempt: 1, error_code: 'runner_error', error_message: 'late', retryable: true },
  })).status, 409)
  assert.equal((await req(env, 'PUT', `/v1/worker/jobs/${job.id}/report/1`, {
    token: WORKER_T, now: t0 + 300, body: Buffer.from('late'),
    headers: { 'X-Lease-Token': lt, 'X-Job-Attempt': '1' },
  })).status, 409)

  // Completed report, chunks, and budgets must be untouched.
  assert.equal(raw.prepare('SELECT state FROM jobs WHERE id = ?').get(job.id).state, 'completed')
  assert.equal(raw.prepare('SELECT COUNT(*) AS n FROM report_chunks WHERE job_id = ?').get(job.id).n, count)
  const budget = raw.prepare('SELECT * FROM storage_budget WHERE id = 1').get()
  assert.equal(budget.active_pdf_bytes, 0)
  assert.equal(budget.active_pdf_jobs, 0)
  assert.equal(budget.used_report_bytes, reportBuf.length)
  assert.equal((await req(env, 'GET', `/v1/jobs/${job.id}/report`, { token: CLIENT_A, now: t0 + 400 })).status, 200)
})

test('streaming body limit without Content-Length, safe async error catch, and worker scope enforcement', async () => {
  const { env } = makeEnv()
  // Unscoped worker token fails closed (401).
  assert.equal((await req(env, 'POST', '/v1/worker/claim', { token: WORKER_UNSCOPED, body: { worker_id: 'x' } })).status, 401)

  // Scoped worker only sees owner-a jobs, never owner-b.
  const jobB = await uploadFullJob(env, makePdf('1'), makePdf('2'), { token: CLIENT_B })
  assert.equal((await (await req(env, 'POST', '/v1/worker/claim', { token: WORKER_SCOPED_A, body: { worker_id: 'wa' } })).json()).job, null)
  const jobA = await uploadFullJob(env, makePdf('3'), makePdf('4'), { token: CLIENT_A })
  const claimedA = (await (await req(env, 'POST', '/v1/worker/claim', { token: WORKER_SCOPED_A, body: { worker_id: 'wa' } })).json()).job
  assert.equal(claimedA.id, jobA.id)
  assert.notEqual(claimedA.id, jobB.id)

  // Oversize streaming body WITHOUT Content-Length against an uploading job is rejected while streaming (400).
  const streamJob = (await (await req(env, 'POST', '/v1/jobs', {
    token: CLIENT_A,
    body: {
      approved_public_only: true,
      rule: { size_bytes: LIMITS.CHUNK_BYTES, sha256: sha('s-rule') },
      policy: { size_bytes: 512, sha256: sha('s-policy') },
    },
  })).json()).job
  const stream = new ReadableStream({
    start(controller) {
      controller.enqueue(new Uint8Array(LIMITS.CHUNK_BYTES + 10))
      controller.close()
    },
  })
  const overReq = new Request(`https://api.example.test/v1/jobs/${streamJob.id}/files/rule/0`, {
    method: 'PUT',
    headers: { Authorization: `Bearer ${CLIENT_A}` },
    body: stream,
    duplex: 'half',
  })
  const overRes = await handleRequest(overReq, env, 1_700_000_000_000)
  assert.equal(overRes.status, 400)
  assert.equal((await overRes.json()).error.code, 'bad_chunk')

  // Async error inside handler is caught safely with no leaked details.
  const brokenDb = {
    prepare() { throw new Error('SECRET SQL DETAILS') },
    async batch() { throw new Error('SECRET SQL DETAILS') },
  }
  const errRes = await req({ ...env, JOBS_DB: brokenDb }, 'GET', '/v1/jobs', { token: CLIENT_A })
  assert.equal(errRes.status, 500)
  const errText = await errRes.text()
  assert.ok(!errText.includes('SECRET SQL'))
})

test('stale attempt 1 paused before batch cannot delete completed attempt 2 report or alter budget', async () => {
  const { env, raw } = makeEnv()
  const t0 = 1_700_000_000_000
  const rBuf = makePdf('R', 512)
  const pBuf = makePdf('P', 512)
  const job = await uploadFullJob(env, rBuf, pBuf, { now: t0 })

  // Attempt 1 claims and uploads its valid report.
  const c1 = await (await req(env, 'POST', '/v1/worker/claim', { token: WORKER_T, now: t0, body: { worker_id: 'w1' } })).json()
  assert.equal(c1.job.attempts, 1)
  const report1 = Buffer.from(JSON.stringify(makeReport(sha(rBuf), sha(pBuf), { attemptTag: 'one' })), 'utf8')
  const count1 = await uploadReportChunks(env, job.id, 1, c1.lease_token, report1, t0 + 100)

  // Pause attempt 1 right before db.batch() inside handleWorkerComplete.
  let batchPauseResolve
  let batchEnteredResolve
  const batchEntered = new Promise((res) => { batchEnteredResolve = res })
  const batchGate = new Promise((res) => { batchPauseResolve = res })
  const origBatch = env.JOBS_DB.batch.bind(env.JOBS_DB)
  let pauseNextBatch = true
  env.JOBS_DB.batch = async (stmts) => {
    if (pauseNextBatch) {
      pauseNextBatch = false
      batchEnteredResolve()
      await batchGate
    }
    return origBatch(stmts)
  }

  const attempt1Complete = req(env, 'POST', `/v1/worker/jobs/${job.id}/complete`, {
    token: WORKER_T,
    now: t0 + 200,
    body: { lease_token: c1.lease_token, attempt: 1, report_size: report1.length, report_sha256: sha(report1), chunk_count: count1 },
  })
  await batchEntered

  // While attempt 1 is paused before db.batch(), its lease expires, attempt 2 claims and completes.
  const t2 = t0 + LIMITS.LEASE_MS + 1000
  const c2 = await (await req(env, 'POST', '/v1/worker/claim', { token: WORKER_T, now: t2, body: { worker_id: 'w2' } })).json()
  assert.equal(c2.job.attempts, 2)
  const report2 = Buffer.from(JSON.stringify(makeReport(sha(rBuf), sha(pBuf), { attemptTag: 'winning-attempt-two' })), 'utf8')
  const count2 = await uploadReportChunks(env, job.id, 2, c2.lease_token, report2, t2 + 100)
  const comp2 = await req(env, 'POST', `/v1/worker/jobs/${job.id}/complete`, {
    token: WORKER_T,
    now: t2 + 200,
    body: { lease_token: c2.lease_token, attempt: 2, report_size: report2.length, report_sha256: sha(report2), chunk_count: count2 },
  })
  assert.equal(comp2.status, 200)

  // Resume attempt 1's stale db.batch(): must return 409 and NOT delete attempt 2's report or alter budget.
  batchPauseResolve()
  const res1 = await attempt1Complete
  assert.equal(res1.status, 409)
  assert.equal((await res1.json()).error.code, 'stale_lease')

  assert.equal(raw.prepare('SELECT state, attempts, report_sha256 FROM jobs WHERE id = ?').get(job.id).state, 'completed')
  assert.equal(raw.prepare('SELECT attempts FROM jobs WHERE id = ?').get(job.id).attempts, 2)
  assert.equal(raw.prepare('SELECT report_sha256 FROM jobs WHERE id = ?').get(job.id).report_sha256, sha(report2))
  assert.equal(raw.prepare('SELECT COUNT(*) AS n FROM report_chunks WHERE job_id = ? AND attempt = 2').get(job.id).n, count2)
  const budget = raw.prepare('SELECT * FROM storage_budget WHERE id = 1').get()
  assert.equal(budget.active_pdf_bytes, 0)
  assert.equal(budget.active_pdf_jobs, 0)
  assert.equal(budget.used_report_bytes, report2.length)

  const fetched = await req(env, 'GET', `/v1/jobs/${job.id}/report`, { token: CLIENT_A, now: t2 + 300 })
  assert.equal(fetched.status, 200)
  assert.equal(Buffer.from(await fetched.arrayBuffer()).equals(report2), true)
})

test('createDigestRunner uses crypto.DigestStream when provided (Cloudflare runtime path)', async () => {
  let constructedWith = null
  const fed = []
  const origDesc = Object.getOwnPropertyDescriptor(crypto, 'DigestStream')
  Object.defineProperty(crypto, 'DigestStream', {
    configurable: true,
    value: class FakeDigestStream {
      constructor(algo) {
        constructedWith = algo
        this._done = null
        this.digest = new Promise((resolve) => { this._done = resolve })
      }
      getWriter() {
        return {
          write: async (chunk) => { fed.push(Buffer.from(chunk)) },
          close: async () => {
            const h = createHash('sha256').update(Buffer.concat(fed)).digest()
            this._done(h.buffer.slice(h.byteOffset, h.byteOffset + h.byteLength))
          },
        }
      }
    },
  })
  try {
    const runner = await createDigestRunner()
    const a = Buffer.from('hello ')
    const b = Buffer.from('suitsai')
    await runner.update(a)
    await runner.update(b)
    const digest = await runner.finish()
    assert.equal(constructedWith, 'SHA-256')
    assert.equal(fed.length, 2)
    assert.equal(digest, sha(Buffer.concat([a, b])))
  } finally {
    if (origDesc) Object.defineProperty(crypto, 'DigestStream', origDesc)
    else delete crypto.DigestStream
  }
})
