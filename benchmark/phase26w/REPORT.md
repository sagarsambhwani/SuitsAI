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

Groq qwen/qwen3.8-27b completed four of twenty responses across two runs. After resuming the first three, request four succeeded. Request five returned HTTP 429 on the original attempt and three retries. No partial hosted scores are included. The verified local archive downloads/26w-groq-initial.jsonl lets the runner resume at request five.

## Independent Groq GPT-OSS 120B run

All 20 frozen jobs were attempted once using openai/gpt-oss-120b, low reasoning effort, strict JSON schema, temperature 0, seed 26 and the original 300 completion token cap. The archive combines the first failed request with the remaining 19 in order. No retries or replacements. No Qwen rows are included.

| Measure | Structured | Added constraint |
|---|---:|---:|
| Usable verdicts | 1/10 | 3/10 |
| Correct usable verdicts | 1/1 | 3/3 |
| Usable public excerpts | 0/3 | 0/3 |
| HTTP 400 | 9 | 7 |

Only case 7 produced a matched pair. Both arms correctly found insufficient evidence for document release when the policy described sending a certificate. The constraint also handled the changed trigger in case 9 and a delayed release in case 10. All four passed the six field checks. This gives no reliable estimate of accuracy or advantage over LFM3, which completed all 20 jobs and matched six labels across the two arms.

Of 16 HTTP 400 responses, 15 reported json_validate_failed. No detailed code was captured on the first attempt. The final quota header reported 79 requests remaining. Successful completions used 260 to 273 tokens including 111 to 127 reasoning tokens. The budget could explain the validation errors, but no failed token counts were available to confirm that. Test a larger budget separately before further model comparisons.

See [audited cases](oss120b.json). Use python -m benchmark.phase26w.oss run in a fresh worktree and python -m benchmark.phase26w.oss audit to replay. The private archive stays outside Git.

## GPT-OSS 120B repeat with 1,024 completion tokens

The [repeat](oss120b-1024.json) used the same ten cases twice. The only request body change was the completion cap. The same model, low reasoning effort, seed, temperature, strict schema, input order and scoring were retained. All 20 returned HTTP 200 and finished normally.

| Metric | Original structured prompt | Added constraint |
|---|---:|---:|
| Usable at 300 tokens | 1/10 | 3/10 |
| Usable at 1,024 tokens | 10/10 | 10/10 |
| Correct at 1,024 tokens | 10/10 | 9/10 |
| Correct public excerpts | 3/3 | 3/3 |
| Correct synthetic controls | 7/7 | 6/7 |
| False gaps | 0 | 0 |
| Missed explicit conflicts | 0/3 | 1/3 |
| Insufficient verdicts | 5 | 6 |
| Correct excluding ambiguous case 3 | 9/9 | 8/9 |

All four previously valid verdicts were unchanged. Fifteen of the 16 previously rejected jobs used over 300 completion tokens on repeat. The earlier cap likely contributed to the failures. Failed token counts were unavailable and provider fingerprints varied, so the cause of each failure remains uncertain.

All 20 answers passed both quote checks and all six field checks. In synthetic case 4, both prompts extracted a 30-day requirement and a commitment to return title deeds only on day 45. The added constraint returned insufficient evidence and missed the conflict. It prevented no false gaps. Keep the original structured prompt as the comparison baseline.

This is one historical rule with three public excerpts and seven synthetic controls, including all explicit conflicts. Five cases are labelled insufficient. These scores measure agreement with author labels on reused excerpts. They do not establish full-document performance or general accuracy. The earlier LFM3 run had a different budget.

Run python -m benchmark.phase26w.oss run-1024 in a fresh worktree with the Phase 24 environment. Replay with python -m benchmark.phase26w.oss audit-1024. The original 300-token defaults and archives remain unchanged.
