import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { examples, importRun, ordered, summary } from '../src/data.ts'
const { runs } = examples.parse(JSON.parse(readFileSync('public/examples.json', 'utf8')))
test('nine pinned model reports, no private sources or unverified drafts', () => {
  assert.equal(runs.length, 9)
  assert.equal(new Set(runs.map((r) => r.id)).size, 9)
  for (const r of runs) {
    for (const f of r.review.findings) {
      if (f.status !== 'gap' || f.flags.length) assert.equal(f.draft, '')
      for (const side of ['rule', 'policy']) {
        const q = f.quotes[side]
        if (q) assert.equal(r.pages[side][q.page - 1].slice(q.start, q.end), q.text)
      }
    }
  }
})
test('review export can be imported without a server', () => {
  const original = runs.find((r) => r.id === 'local-2')
  const r = importRun(JSON.stringify(original.review), 'demo.json')
  assert.deepEqual(r.review, original.review)
  assert.equal(ordered(r)[0].status, 'gap')
  assert.equal(summary(r).length, 5)
  assert.throws(() => importRun('{"review_required":false}', 'bad.json'))
})
