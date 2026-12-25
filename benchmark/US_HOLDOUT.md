# Unseen US passage comparison

The trial code was frozen in bb88385 before choosing the US sources. The ten cases and labels were frozen in 2436e7b before inference. Historical benchmark inputs remain unchanged. The test author selected excerpts and assigned labels. No second reviewer adjudicated them. Unseen means held out from this development cycle. The model may have encountered public documents during pretraining.

## Source material

Download the following to the ignored downloads directory. The runner checks SHA-256 before extraction. Page numbers are one-based PDF positions.

| Local name | Source | Pages |
| --- | --- | --- |
| 1005.pdf | [2024 CFR, Regulation E §1005.11](https://www.govinfo.gov/content/pkg/CFR-2024-title12-vol8/pdf/CFR-2024-title12-vol8-sec1005-11.pdf) | 1–2 |
| 1026.pdf | [2024 CFR, Regulation Z §1026.13](https://www.govinfo.gov/content/pkg/CFR-2024-title12-vol9/pdf/CFR-2024-title12-vol9-sec1026-13.pdf) | 2 |
| chase.pdf | [Chase deposit account agreement](https://www.chase.com/content/dam/chase-ux/documents/personal/checking/deposit-account-agreement.pdf) | 14 |
| bofa.pdf | [Bank of America billing rights](https://secure.bankofamerica.com/content/documents/CG2/Billing%20Rights/en_us/BillingRightsNTECreditCard.pdf) | 1 |

The exercise compares text only. Dates, entity coverage, complete documents and execution were outside scope. The selected ordinary deadline omits the surrounding exceptions on purpose to isolate one timing comparison. The extension pair leaves cross-references unresolved and uses different wording at the boundary day. The notice excerpt leaves the form of acknowledgment unstated. The resolution excerpt leaves the billing-cycle limit unstated. These three received unknown labels before testing. Five altered clauses are synthetic and the final pair combines unrelated duties. No conclusions about either bank follow.

## Method

Use local Ollama with the pinned lfm3:1.7b digest in [paired.py](paired.py), pypdf 6.14.2 and the review dependencies. Set REVIEW_PORT to the local port. Run `python -m benchmark.paired` and capture JSON lines in a separate file for replication. Run `python -m benchmark.score_us` to score the archived run. Both arms use temperature zero, 16,384 context and 8,192 output tokens. The prior prompt runs first for each pair. No retries. Timings include cold start and cache effects.

Raw means the emitted relation before application validation. Accepted means the model response passed the output contract. Workflow replays the application's evaluate function on the same response, discarding model output for preblocked pairs. It tests neither retrieval nor database persistence. A possible gap maps to conflict, matching bounds to consistent and insufficient to unknown for comparison only. Neither positive status establishes compliance. Sentence-ending punctuation is a rough truncation indicator. The US run stores labels and diagnostics only, so rationale accuracy is unscored.

## Known-case regression

[Original](LFM_CHALLENGE.md) and [trial](lfm-regression.jsonl) use the same eight labels, 12,288 context and 8,192 output tokens. To repeat, use the original benchmark.lfm_challenge harness with Trial.compare assigned to DeliberateModels.compare before main. The trial returned 8/8 correct labels versus 3/8. All eight explanations ended with punctuation. The Union explanation incorrectly described charging the customer. The workflow still deferred both conditional conflicts. Do not use this regression score to forecast generalization.

The trial is available locally with REVIEW_LFM_TRIAL=1 before starting review_local.py. The default stays unchanged. No model-callable verification tools were added.

## Decision — keep the trial disabled by default

| Metric | Prior | Trial |
| --- | ---: | ---: |
| Raw labels correct | 7/10 | 4/10 |
| Accepted correct, all cases counted | 7/10 | 4/10 |
| Planted conflicts detected by model | 3/4 | 1/4 |
| Raw unknown | 4/10 | 6/10 |
| Rejected output | 0 | 1 |
| Reasons ending at 500 without terminal punctuation | 3 | 0 |
| Workflow agreement under the mapping above | 7/10 | 5/10 |
| Workflow gaps detected | 2/4 | 1/4 |
| Workflow false alarms on aligned pairs | 1/2 | 2/2 |
| Median seconds per inference | 22.93 | 74.51 |

| Pair | Expected | Prior raw | Trial raw | Prior workflow | Trial workflow |
| --- | --- | --- | --- | --- | --- |
| Ordinary | consistent | consistent | conflict | match | gap |
| Notice | unknown | unknown | conflict (rejected) | defer | defer |
| Extension | unknown | consistent | unknown | defer | defer |
| Cycles | unknown | unknown | unknown | defer | defer |
| Slower | conflict | conflict | conflict | gap | gap |
| Faster | consistent | conflict | conflict | gap | gap |
| Waiver | conflict | unknown | unknown | defer | defer |
| Longer | conflict | conflict | unknown | defer | defer |
| Late | conflict | conflict | unknown | gap | defer |
| Different | unknown | unknown | unknown | defer | defer |

[Recorded outputs](us-results.jsonl). All calls stopped normally. The notice diagnostic failed validation after emitting a label. The workflow had independently blocked that pair. Neither workflow marked any planted conflict as matching. The trial never predicted consistent, even on both aligned controls. The apparent gain on familiar cases did not transfer. Ten related pairs from two banks are too few for a population estimate.

Retire these documents from future blind scoring. Keep them as regressions. Before another candidate, use separately reviewed labels on new source families, include both stronger and weaker terms, and report performance by document as well as by pair. Keep release blocked.
