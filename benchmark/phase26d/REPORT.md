# Phase 26D · Decision quality and evidence quality

**Keep automated clearance disabled.** In an externally labeled contract check, two answers cited the exact reference passages and reversed their meaning. In a separate banking replay, one answer that passed the earlier paragraph test left out three physical lines. The evaluator now preserves strict scoring and records each type of failure separately.

[Protocol](PROTOCOL.md) · [Recount and case details](results.json) · [Groq responses](responses.jsonl) · [Bank review instructions](REVIEW.md)

## 1. External check of claim understanding

Groq Qwen3.8 27B judged 32 propositions on eight published agreements. Each proposition has a decision and a set of evidence IDs. The reference comes from the publisher of the test set. All 32 replies were structurally valid.

| Outcome | Claims | Meaning |
|---|---:|---|
| Correct relation and exact evidence | 18 | Includes 13 correctly identified unmentioned claims with no evidence required |
| Correct relation, all reference evidence plus extra text | 4 | Complete coverage. The relevance of the additions remains unverified. |
| Correct relation, missing reference evidence | 2 | A correct decision with an incomplete citation set |
| Wrong relation | 8 | Includes two false affirmations on contradicted claims |
| **Total** | **32** | **24 correct decisions, 18 strict matches** |

The model recovered 16 of 23 reference spans and returned ten additional spans, for 16/26 precision. All cited IDs resolved to real, nonblank spans. Of 17 claims requiring affirmative or contradictory evidence, nine had the right decision and every reference span. Five of those nine matched the citation set exactly. These are distinct measures. Source existence does not establish that a claim follows from the text.

| Publisher label | Predicted supported | Predicted contradicted | Predicted unmentioned |
|---|---:|---:|---:|
| Supported | 7 | 0 | 2 |
| Contradicted | **2** | 4 | 2 |
| Unmentioned | 0 | 2 | 13 |

In document 77, claim nda-20 concerned possession after the agreement ended. In document 85, claim nda-17 concerned permission to copy. In both cases the model predicted support where the reference gave contradiction, even with the same evidence IDs. These are errors on a contract benchmark. They do not measure the bank workflow's false-clearance rate.

### Method and attribution

- [ContractNLI](https://stanfordnlp.github.io/contract-nli/) by Yuta Koreeda and Christopher D. Manning, [Findings of EMNLP 2021](https://aclanthology.org/2021.findings-emnlp.164/). Dataset provided by Hitachi America, Ltd. under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). This benchmark uses a derived subset, one-based IDs, span coordinates and hashes, and reformatted labels. The PDFs and full contract text are excluded from Git.
- Commit `595fa1a` froze the protocol. Commit `86bb9d5` fixed the [claims, span offsets, source hashes and message digests](external.json), adapter and decision scorer. We had inspected split structure, lengths and class counts. We chose the eight shortest documents containing all three classes, taking one claim per class and a fourth by deterministic hash order. This is a small selected diagnostic, without independent proof of pretraining novelty. Questions within each document are correlated.
- The adapter checked every non-whitespace character against the original spans. A whitespace-only entry in document 85 kept its number but could not earn citation credit. The eight requests contained only published text spans and hypotheses. Answers had to identify the relation and cite spans. Temperature zero, seed 42, no thinking, 768 output tokens for four claims, one request per document, no retries. No reference labels were sent. The public data split differs from RBI and bank policy comparison.
- The scorer keeps the original exact reference. An explicit alternate must be a complete evidence set. It never combines fragments from competing alternatives for full credit. No alternatives were added to the publisher labels. Invalid responses remain in the denominator.

## 2. Banking evidence selection

[Phase 26C](../phase26c/REPORT.md) asked for evidence, trigger and exception IDs. Its responses contained no verdicts. The decision and safety fields remain unmeasured.

| Approach | Earlier strict matches | Exact evidence text | Complete text with extras | Missing text | Strict plus exact text |
|---|---:|---:|---:|---:|---:|
| Physical lines | 3/8 | 4 | 3 | 1 | 2/8 |
| Whole paragraphs | 1/8 | 6 | 2 | 0 | 1/8 |
| Separate questions | 2/8 | 6 | 1 | 1 | 2/8 |

The three text columns partition each set of eight cases. In P07 a two-line selection touched all required paragraphs but omitted three of five lines. The original paragraph rule gave credit. Both scores remain visible. Across the three approaches there were respectively five, six and five cases with extra condition labels. Counting extra text separately did not solve these interpretation errors.

These eight windows were selected and labeled by one curator. A previous model review had two missing answers and four disagreements. The new blind review form hides those answers and labels. **No independent human approvals have been recorded.** Missing or disputed reviews remain pending. There is no automatic release gate based on these results.

## 3. Banking safety controls

These archived tasks compared selected policy passages. A workflow match concerns comparable bounds only. The controls include constructed mutations. The two US versions use the same ten cases and must not be pooled as independent observations.

| Archive | Known conflicts | Model flagged | Model falsely matched a conflict | Model matched an unknown | Workflow flagged | Workflow falsely matched conflict or unknown |
|---|---:|---:|---:|---:|---:|---:|
| [ATM](../LFM_CHALLENGE.md) | 4 | 1 | 1 | 0 | 2 | 0 |
| [US prior](../US_HOLDOUT.md) | 4 | 3 | 0 | 1 | 2 | 0 |
| US trial | 4 | 1 | 0 | 0 | 1 | 0 |

The ATM amount reduction received a raw model match. The workflow flagged a possible gap. The US prior raw answer matched an uncertain extension case, which the workflow deferred. An abstention on a known conflict is a missed detection. Zero observed false workflow matches here is insufficient for a safety claim. The archived logs cannot support an independent citation score.

## Checks and decision

All 191 tests in the Phase 25–26 and document suites passed with one existing configuration warning for `asyncio_mode`. Local Chrome checks used synthetic reviewer input to verify navigation, blocked incomplete exports, alternatives, unresolved cases and JSON export, including a 390-pixel viewport. No mock review entered the results.

Continue with human adjudication of the eight bank windows. For future blind evaluations, collect independent references before inference and reserve different document families. Keep citations and the meaning of the cited passage as separate checks. No app defaults, demo behavior or production decisions changed.
