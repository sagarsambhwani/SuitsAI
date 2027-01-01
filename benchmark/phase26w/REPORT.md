# Phase 26W | Does explicitly requiring contradiction help?

**Decision so far** Keep the new constraint out of the product. LFM3 classified every example as a gap in both arms. This is a narrow diagnostic, with no estimate of general compliance accuracy.

| LFM3 on 10 cases | Structured | Added constraint |
|---|---:|---:|
| Correct published excerpts | 0/3 | 0/3 |
| Correct synthetic controls | 3/7 | 3/7 |
| False gaps | 7/7 | 7/7 |
| Missed explicit contradictions | 0/3 | 0/3 |
| Both quote anchors present | 10/10 | 10/10 |
| All six field checks passed | 9/10 | 8/10 |
| Correct excluding case 3 | 3/9 | 3/9 |

Case 2 names the bank, release and a 30-day limit after full repayment. Both responses captured those details and still called a gap. In case 5 the deadline governs borrower pickup. In case 7 it governs another document. Case 9 starts the clock at a request. All three also triggered gaps. The prompt did not solve this decision error. Anchor checks only establish that the expected text is present. They cannot establish that the model interpreted it correctly.

## Scope and replay

See [protocol](PROTOCOL.md), [inputs and source URLs](cases.json) and [results](results.json). One historical RBI clause, three public excerpts and seven invented controls. The excerpts omit context. Case 3 uses passive language and a foreclosure trigger, so its label is debatable. All explicit contradictions are invented. No PDF ingestion or conclusions on a bank's compliance were tested.

From the worktree root use `python -m benchmark.phase26w.run local` and `python -m benchmark.phase26w.run groq` with the existing Phase 26 environment. The runners exclusively create ignored output files. Use `python -m benchmark.phase26w.audit --local-only` for local replay and omit the flag for a strict two-model audit. The original raw responses remain in the worktree.

## Hosted comparison pending

Groq qwen/qwen3.8-27b returned three of twenty responses. Request four received HTTP 429 on the original attempt and three retries. No partial hosted scores are included. The interrupted archive is saved as downloads/26w-groq-initial.jsonl. The existing hosted runner checks the successful prefix against the frozen prompts before continuing with request four on the next run.
