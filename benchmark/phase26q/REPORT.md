# Phase 26Q | Skip the second pass

Neither model recovered a complete action. The second pass doubled the number of calls. Groq used 2,512 tokens for extraction and another 3,849 for review. No production changes.

| Measure | Local first | Local revised | Groq first | Groq revised |
|---|---:|---:|---:|---:|
| Complete actions out of 18 | 2 | 2 | 16 | 16 |
| Complete passages out of 8 | 0 | 0 | 7 | 7 |
| Located actions | 10 | 10 | 16 | 16 |
| Correct explicit exceptions out of 4 | 1 | 1 | 4 | 4 |
| Missing separate duty | 4 | 4 | 1 | 1 |
| Located permissions labeled required | 2 | 2 | 0 | 0 |
| Unmatched predictions labeled required | 8 | 8 | 1 | 1 |
| Invalid answers or abstentions | 0 | 0 | 0 | 0 |

On both models there were zero gained or lost complete actions, zero gained or lost exception matches, and zero newly flagged duties by the frozen quote-based measure. Neither met the improvement criterion.

## What happened

Groq repeated every first answer verbatim. In section 238.158, one quote combined the companies' obligation to furnish information with the Board's option to require it. Both references lost separate credit. This accounts for the unmatched required prediction and the missing duty. It is a failure to separate the actions, not evidence of a fabricated requirement.

LFM3 changed responses for 238.158, 263.27 and 269b.520. It changed an actor, altered punctuation and expanded exception text. None of those edits changed which actions passed. Some differences are invisible to the scorer. For instance an overlong exception can contain the expected anchor while including unrelated text. Actor changes on unmatched quotes also receive no credit.

## Limits and replay

Eight new [GovInfo passages](https://www.govinfo.gov/content/pkg/CFR-2024-title12-vol4/xml/CFR-2024-title12-vol4.xml) from one historical US volume. The references are provisional and the measurements apply only to this review prompt. No independent legal validation or full-document claim. Compare within the same model and source, since each model reviews its own draft.

[Protocol](PROTOCOL.md) | [Frozen cases](cases.json) | [Per-action notes](results.json) | [Local first](26q-first-local.jsonl) and [review](26q-review-local.jsonl) | [Groq first](26q-first-groq.jsonl) and [review](26q-review-groq.jsonl)

Run `python -m benchmark.phase26q.audit` to recount both passes, or `python -m pytest -q benchmark/phase26q` to check the scorer and draft fingerprints. For new inference in the Phase 26L environment run `python -m benchmark.phase26q.run local` and `python -m benchmark.phase26q.run groq` with unused output paths.

Next test single-pass comparison on fresh regulation and policy pairs with separate citations. Track missed gaps and unsupported findings.
