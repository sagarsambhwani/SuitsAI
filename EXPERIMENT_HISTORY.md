# VoyagerAI experiment history

**Release remains blocked.** The system can flag some numeric conflicts in selected passages. The original PDF audit found that whole requirements can disappear before search. We still need independently reviewed examples to verify whether a proposed policy change is correct.

[Product decisions](PRODUCT_BOARD.md) · [Recovery guide](RECOVERY.md) · [Milestone tags](https://github.com/sagarsambhwani/SuitsAI/tags)

## What we learned

| Work | Evidence | Decision |
| --- | --- | --- |
| [Strict baseline](evidence/README.md) | With silent fallbacks disabled, all four attempts stopped before model inference. | Keep the failure record. Report unavailable dependencies explicitly. |
| [01–08 · Review pipeline](benchmark/FIRST_RUN.md) | The numeric check missed 3 conflicts in 12 independent cases. All four live Qwen comparisons abstained. | Retain source pages, verifiable quotes and human review. Keep unresolved cases in the denominator. |
| [09 · Evidence and scope](benchmark/SCOPE.md) | A search window can combine unrelated payment events. A policy promise alone cannot establish operational performance. | Check the event, scope and evidence separately. The [hybrid proposal](PRODUCT_BOARD.md) leaves model-directed tool use for later. |
| [10 · LFM3 1.7B](benchmark/LFM_CHALLENGE.md) | The model identified 1 of 4 planted conflicts. The workflow flagged both numeric changes but deferred both conditional changes. | Score the model and the full workflow separately. |
| [11–12 · Reasoning trial](benchmark/US_HOLDOUT.md) | Asking for scope and terms first raised correct labels from 3/8 to 8/8 on familiar examples. On ten unseen US pairs, correct labels fell from 7 to 4 and workflow agreement fell from 7 to 5. | Leave the trial disabled. A correct label can still come with a wrong explanation. |
| [13 · Evaluation design](benchmark/GENERALIZATION.md) | Practice cases and previously inspected sources can influence development. | Freeze labels before inference, separate source families and retire evaluated samples from blind use. |
| [14–19 · Static demo](benchmark/DEMO.md) | The demo replays saved comparisons and labeled simulations. | Use it to demonstrate review and navigation. Exclude it from live accuracy measurements. |

## Finding the right evidence

ObliQA supplies extracted passages. Recall@5 measures how much labeled evidence appears in the first five results. Each row uses its own sample, so compare methods within a row.

| Experiment | Result | Decision |
| --- | --- | --- |
| [20 · Retrieval](benchmark/OBLIQA.md) | On 100 questions, BM25 reached 72.33% recall and Nomic reached 60.92%. | Keep BM25 as the lexical baseline. |
| [21 · Related passages](benchmark/PHASE21.md) | On 500 fresh questions, recall rose from 69.00% to 73.87%. Complete evidence for questions requiring multiple passages rose from 13 to 24 of 128. | Keep this method as the experimental baseline. Most multi-passage cases still lacked evidence. |
| [22 · Splitting questions](benchmark/PHASE22.md) | On another 500 questions, recall moved from 73.60% to 73.75%. Complete multi-passage results stayed at 21/115. Median latency rose from 2.15 to 5.46 ms. | Leave the split-and-merge method out of the app. |

## Where evidence goes missing

[Phase 23 · Original PDF audit](https://github.com/sagarsambhwani/SuitsAI/blob/b36f71bf9ea5320ebcd1f43bcbc8ef170b5fa4e9/benchmark/phase23/REPORT.md) remains on a separate branch. It tested the application at `74211e6` with 20 RBI and 40 bank PDFs.

- The pipeline accepted 53 of 60 files. Of 1,026 accepted pages, 175 generated no suggested clauses. Suggestions covered 45.63% of nonspace characters on RBI pages. This measures text coverage, not obligation recall.
- Of 48 diagnostic comparisons, 18 stopped before search, 6 found no candidate and 24 returned insufficient evidence. These probes had no independently verified change labels.
- Next, test clauses that cross pages, table continuations and explicit reporting of skipped regions. Reuse known cases for regression and reserve fresh, independently labeled documents for evaluation.

## Recover a completed phase

Each archived `recovery/<name>` branch has an annotated `milestones/<name>` tag pointing to its final commit. All 25 commits are ancestors of `recovery/v2` at `74211e6`. The tags preserve the original code, tests and tracked reports. Ignored downloads and local model files are outside Git.

Use `git tag --list 'milestones/*'` to list snapshots and `git show milestones/12-holdout` to inspect one. To resume work from it, run `git switch -c revisit/12-holdout milestones/12-holdout` in a clean checkout.
