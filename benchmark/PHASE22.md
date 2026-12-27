# Phase 22 · Query decomposition

**Decision** Retain the Phase 21 experimental baseline. This splitter and merge do not improve multi-passage coverage. No application or model changes.

## Protocol

Reuse the Phase 21 development sample (500 questions). Freeze the code and development results in b997ee8. Take the first 500 unique remaining test questions sorted by SHA-256 of question ID, excluding normalized text in training, development and both earlier evaluation samples. The corpus is unchanged. Of 500 fresh questions, 242 share a reference with the Phase 20 sample or Phase 21 development or evaluation samples. Retire these 500 questions from future blind use.

The candidate uses simple clause boundaries including conjunctions, groups short fragments and issues at most three subqueries. This is a lexical heuristic, not verified obligation extraction. Keep the first two whole-question hits. Award a bonus based on the strongest subquery rank in the first ten, then fill the remaining three positions without duplicates. Both arms use the same Phase 21 lexical index, a five-passage budget and alternating timing order. No labels enter either search. See [Phase 21](PHASE21.md) for limitations.

## Results

Development Recall@5 moved from 73.37% to 73.94%. Complete multi-reference retrieval fell from 18 to 17 of 131. No changes after development.

| Fresh questions | R@1 | R@3 | R@5 | All in five | Multi R@5 | Multi complete | Median / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| Phase 21 |57.27%|69.92%|73.60%|334/500|47.83%|21/115|2.15 / 3.51|
| Split and merge |57.27%|68.88%|73.75%|335/500|47.61%|21/115|5.46 / 8.86|

Mean Recall@5 gain +0.15 percentage points, paired 95% bootstrap interval −0.15 to +0.60 (10,000 question resamples, seed 21). One improvement and one regression. Recall@3 worsened on six and improved on one. Query times exclude indexing.

## Audit

Replayed 2,000 top-five lists and verified missing identifiers using the same splitter and index with an alternate merge calculation. All 58 recovery checks passed. Legacy integrations were outside scope. On fresh data 308 questions split, including 84 of 115 multi-reference questions. The top-five set changed on 157 questions. On 12 multi-reference questions at least one subquery placed a required passage absent from the baseline five in its first ten. None reached the final five. This diagnoses a candidate selection problem on that subset. It does not establish that another merge will improve overall accuracy. Next measure candidate coverage and lost relevant passages separately on development data.

Use the [pinned corpus](OBLIQA.md) and NLTK 3.10.3. Run python -m benchmark.phase22_audit to check archived records. For fresh timing measurements in a disposable worktree, move both result files aside, then run python -m benchmark.phase22 dev and python -m benchmark.phase22 fresh. Output files are exclusive-create.

[Development](phase22-dev.jsonl) · [Fresh results](phase22-fresh.jsonl) · [Audit](phase22_audit.py)
