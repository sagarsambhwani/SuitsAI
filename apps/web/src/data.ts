import { z } from 'zod'
const count = z.number().int().nonnegative()
const quote = z.object({ page: count.positive(), start: count, end: count, text: z.string() })
const site = z.object({
  action: quote,
  variants: z.array(z.object({ fields: z.record(z.string(), quote), windows: z.string().array() })),
  disagreement: z.boolean(),
  overlaps: count.array(),
})
const extraction = z.object({
  source: z.string().regex(/^[a-f0-9]{64}$/),
  status: z.literal('unreviewed_candidates'),
  pages: count.positive(),
  covered_pages: count,
  unseen_by_page: count.array(),
  available: count,
  selected: count,
  skipped: count,
  invalid: z.string().array(),
  empty: z.string().array(),
  rejected: z.string().array(),
  duplicates: count,
  disagreements: count,
  sites: site.array(),
})
const verdict = z.enum(['gap', 'aligned', 'insufficient'])
const finding = z.object({
  page: count.positive(),
  input: z.string(),
  status: z.union([verdict, z.literal('review')]),
  proposed: verdict,
  reason: z.string(),
  draft: z.string(),
  flags: z.string().array(),
  links: z.object({ rule: count.array(), policy: count.array() }),
  quotes: z.object({ rule: quote.nullable(), policy: quote.nullable() }),
})
export const review = z.object({
  review_required: z.literal(true),
  rule: extraction,
  policy: extraction,
  uncovered: count.array(),
  findings: finding.array(),
  comparisons: z.array(
    z.object({ input: z.string(), page: count, policy_pages: count.array(), count: count.nullable() }),
  ),
})
export const examples = z.object({
  version: z.literal(1),
  runs: z
    .array(
      z.object({
        id: z.string(),
        title: z.string(),
        model: z.string(),
        review,
        sources: z.array(z.url({ protocol: /^https$/ })),
        pages: z.object({ rule: z.string().array(), policy: z.string().array() }).optional(),
      }),
    )
    .nonempty(),
})
export type Run = z.infer<typeof examples>['runs'][number]
export type Finding = z.infer<typeof finding>
export type Status = Finding['status']
export type Side = 'rule' | 'policy'
export const names: Record<Status, string> = {
  gap: 'Potential gap',
  aligned: 'Aligned',
  insufficient: 'Insufficient evidence',
  review: 'Needs review',
}
export const model = (r: Run) =>
  (
    ({
      LFM3: 'LFM3 1.7B',
      'openai/gpt-oss-120b': 'GPT-OSS 120B',
      'gemini-4-hydrogen': 'Gemini Hydrogen',
    }) as Record<string, string>
  )[r.model] || r.model
export function ordered(r: Run) {
  const order = ['gap', 'aligned', 'insufficient', 'review']
  return [...r.review.findings].sort((a, b) => order.indexOf(a.status) - order.indexOf(b.status))
}
export function summary(r: Run) {
  const d = r.review
  return [
    [
      'Ingestion',
      d.rule.pages + d.policy.pages + ' pages',
      { regulation: d.rule.source, policy: d.policy.source, pages: [d.rule.pages, d.policy.pages] },
    ],
    [
      'Extraction',
      d.rule.sites.length + d.policy.sites.length + ' actions',
      { rule: d.rule.sites, policy: d.policy.sites },
    ],
    ['Retrieval', d.comparisons.length + ' searches', d.comparisons],
    [
      'Comparison',
      d.findings.length + ' proposals',
      d.findings.map((f) => ({ page: f.page, proposed: f.proposed, reason: f.reason })),
    ],
    [
      'Verification',
      d.findings.filter((f) => f.status === 'review').length + ' held',
      {
        uncovered: d.uncovered,
        invalid: [...d.rule.invalid, ...d.policy.invalid],
        checks: d.findings.map((f) => ({ status: f.status, flags: f.flags })),
      },
    ],
  ] as const
}
export function importRun(raw: string, title: string): Run {
  const data = review.parse(JSON.parse(raw))
  return {
    id: 'imported',
    title: title.replace(/\.json$/i, '') || 'Local report',
    model: 'Local import',
    sources: [],
    review: data,
  }
}
export function topic(f: Finding) {
  const s = f.quotes.rule?.text
  if (!s) return 'Unverified proposal'
  const t = s
    .replace(/^.*?\b(must|shall|should|will)\s+/i, '')
    .replace(/\s+(within|for at least|before|after|during)\b.*$/i, '')
    .replace(/[.]$/, '')
  return t.charAt(0).toUpperCase() + t.slice(1)
}
export function download(r: Run) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(r.review, null, 2)], { type: 'application/json' }),
  )
  const a = document.createElement('a')
  a.href = url
  a.download = r.id + '-review.json'
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
