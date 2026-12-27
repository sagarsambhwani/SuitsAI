# Phase 21 · Retrieving related passages

**Keep this candidate experimental.** The primary measure is macro Recall@5 on 500 fresh ObliQA questions, with the multi-reference subset reported separately. See [Phase 20](OBLIQA.md) for pinned inputs, scope and reuse caveats. All 13,012 nonblank passages participate. No inference, application changes or label-based ranking.

## Development

On the first 500 development questions by SHA-256 of question ID, plain BM25 missed 252 required references at five. Of those, 127 appeared at ranks 6–100, 80 shared a document with a correctly retrieved reference, 30 were within three nonblank records of one, and two had a detected direct link. These counts overlap. Link detection checks for a dotted passage identifier in either passage. It misses indirect references, alternative numbering and references to parent sections. It cannot establish that legal dependencies are rare.

Development trials (Recall@1 / @3 / @5, then multi-reference @5):

- BM25 baseline 49.84 / 64.94 / 70.04 / 40.61%.
- Stemmed unigrams and adjacent word pairs 54.96 / 69.64 / 73.44 / 44.43%.
- Adding local support without protecting first rank 43.92 / 68.67 / 73.37 / 45.70%.
- Frozen candidate preserving the first phrase-aware result 54.96 / 69.71 / 73.37 / 45.70%.

Chosen for multi-reference coverage. BM25 scores the stemmed words and bigrams. The top 100 receive reciprocal rank weights starting at 1/10. Each of the first ten contributes 26% of its weight divided by distance to neighbours within three positions in the same document. The first lexical hit stays first. Distance is a heuristic and does not establish a dependency. The development ablation suggests phrase features explain most of the overall gain. Only baseline and frozen candidate ran on fresh questions.

## Fresh results

The algorithm and sampling code were committed in dce775a before running the fresh split. Select 500 test questions in hash order excluding normalized text seen in train, dev, the Phase 20 sample or earlier selections. New questions share the same regulatory corpus. This is not a test of new institutions or unseen document families.

| Method | Recall@1 | @3 | @5 | All refs in five | Multi @5 | Multi complete | Median / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| BM25 |53.62%|65.27%|69.00%|304/500|42.19%|13/128|1.97 / 3.43|
| Candidate |55.99%|70.03%|73.87%|332/500|47.92%|24/128|2.90 / 5.15|

At five the candidate improved 46 questions, hurt 14 and tied 440. The mean gain was 4.87 percentage points (paired question bootstrap 95% interval +2.5 to +7.3, 10,000 draws, seed 21). Multi-reference gain +5.73 points (interval +2.08 to +9.64). The first-rank interval includes zero. These are question-level intervals, without adjustment for related source passages. Of 500 queries, 87 retrieved no reference and 81 retrieved only some. No target from Phase 20 was reached. Query timings exclude indexing and alternate arm order.

## Reproduction

Use the same pinned data as Phase 20 and NLTK 3.10.3. Run python -m benchmark.phase21_audit from the root to verify the saved files. To repeat the timed run use a separate worktree, move the archived JSONL files aside, then run python -m benchmark.phase21 dev and python -m benchmark.phase21 fresh. Exclusive file creation protects existing results. Each record contains question ID, both top fives, missed identifiers and latency. No document text or vectors are committed.

[Development records](phase21-dev.jsonl) · [Fresh records](phase21-fresh.jsonl) · [Ranking audit](phase21_audit.py)

## Audit findings

An alternate implementation reproduced all 2,000 top-five rankings, missing sets and aggregate scores across both splits. It shares preprocessing, sample selection and label mapping. All 56 recovery checks passed. The legacy integration suite was outside scope.

219 fresh questions share at least one reference with the 500 development or 100 Phase 20 questions. In an exploratory check on the other 281, Recall@5 rose from 76.72% to 82.71% and complete retrieval from 203 to 221. This subset still uses familiar documents. Retire all 500 fresh questions from blind use.
