import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import {
  formatStage,
  getReport,
  jobToRun,
  sha256Hex,
  submitJob,
  validateApiUrl,
} from '../src/api.ts'

const makePdf = (tag, size = 1024) => {
  const b = new Uint8Array(size).fill(tag.charCodeAt(0))
  b.set(new TextEncoder().encode('%PDF-1.7\n'), 0)
  return b
}

test('validateApiUrl enforces https except localhost', () => {
  assert.equal(validateApiUrl('https://suitsai-jobs-api.example.workers.dev/'), 'https://suitsai-jobs-api.example.workers.dev')
  assert.equal(validateApiUrl('http://127.0.0.1:8787'), 'http://127.0.0.1:8787')
  assert.throws(() => validateApiUrl('http://insecure.example.com'))
})

test('submitJob validates approval, PDF magic, duplicate hashes and uploads chunks', async () => {
  const conn = { apiUrl: 'https://api.example.test', token: 'client-token-0123456789' }
  const rule = makePdf('R', 600_000)
  const policy = makePdf('P', 1024)

  await assert.rejects(() => submitJob(conn, { title: 't', ruleBytes: rule, policyBytes: policy, approvedPublicOnly: false }))
  await assert.rejects(() => submitJob(conn, { title: 't', ruleBytes: new Uint8Array(100), policyBytes: policy, approvedPublicOnly: true }))
  await assert.rejects(() => submitJob(conn, { title: 't', ruleBytes: rule, policyBytes: rule, approvedPublicOnly: true }))

  const calls = []
  const origFetch = globalThis.fetch
  globalThis.fetch = async (url, init) => {
    calls.push({ method: init.method, url: String(url), headers: init.headers })
    if (String(url).endsWith('/v1/jobs') && init.method === 'POST') {
      return new Response(JSON.stringify({ job: { id: 'a'.repeat(32), state: 'uploading', chunk_bytes: 524_288 } }), { status: 201 })
    }
    if (String(url).includes('/files/')) return new Response(JSON.stringify({ ok: true }), { status: 200 })
    if (String(url).endsWith('/finalize')) {
      return new Response(JSON.stringify({ job: { id: 'a'.repeat(32), state: 'queued', chunk_bytes: 524_288 } }), { status: 200 })
    }
    throw new Error('Unexpected fetch ' + url)
  }
  try {
    const job = await submitJob(conn, { title: 'Pair', ruleBytes: rule, policyBytes: policy, approvedPublicOnly: true })
    assert.equal(job.state, 'queued')
    // 1 create + 2 rule chunks + 1 policy chunk + 1 finalize
    assert.equal(calls.length, 5)
    assert.ok(calls[0].headers['Idempotency-Key'])
    assert.equal(calls[1].headers['X-Chunk-Sha256'].length, 64)
  } finally {
    globalThis.fetch = origFetch
  }
})

test('getReport checks SHA-256 header and validates real Phase 28 schema', async () => {
  const examples = JSON.parse(readFileSync('public/examples.json', 'utf8'))
  const sample = examples.runs.find((x) => x.id === 'local-2')
  const raw = new TextEncoder().encode(JSON.stringify(sample.review))
  const digest = await sha256Hex(raw)
  const conn = { apiUrl: 'https://api.example.test', token: 'client-token-0123456789' }

  const origFetch = globalThis.fetch
  globalThis.fetch = async () =>
    new Response(raw, { status: 200, headers: { 'X-Report-Sha256': digest } })
  try {
    const parsed = await getReport(conn, 'a'.repeat(32))
    assert.equal(parsed.review_required, true)
    const run = jobToRun({ id: 'a'.repeat(32), title: 'Cloud run', state: 'completed' }, parsed)
    assert.equal(run.id, 'cloud-' + 'a'.repeat(32))
    assert.equal(formatStage({ state: 'queued', stage: null }), 'Queued · waiting for laptop worker')
  } finally {
    globalThis.fetch = origFetch
  }
})
