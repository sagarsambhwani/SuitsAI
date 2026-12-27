# Phase 20 · ObliQA retrieval audit

**Decision** Keep BM25 as the next experimental baseline. No arm passed any proposed target. Neither production ranking nor model prompts changed.

[RegNLP ObliQA](https://github.com/RegNLP/ObliQADataset/tree/c1b2c3c04aee1f6ce75f76106ce13af672d48e02) supplies synthetic questions against ADGM documents. Frozen protocol 165dce0. The first 100 of 2,786 test questions sorted by SHA-256 of QuestionID yielded 79 single and 21 multi-passage questions. All 127 references matched unique rows by document, passage number and whitespace-normalized text. References covered 22 documents. No sampled question text matched train or dev after lowercasing and trimming. This does not exclude paraphrases or pretraining exposure. Retire these questions from blind use.

## Results

Each question contributes the fraction of its distinct reference passages found in the first k positions. Any and complete count questions with at least one or all references in five. Multi is mean recall at five on the 21 multi-passage questions.

| Arm | R@1 | R@3 | R@5 | Any | Complete | Multi | Median / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| BM25 |46.58%|66.58%|72.33%|79|66|39.68%|4.12 / 17.61|
| Nomic |43.58%|56.42%|60.92%|66|57|28.17%|153.66 / 320.21|
| Reciprocal rank fusion |50.08%|63.58%|73.00%|79|67|38.10%|161.33 / 332.18|
| Proposed target |70%|85%|90%| | | | |

Fusion beat BM25 on eight questions and lost on eight at five. The paired 95% bootstrap interval for the mean change was −6.5 to +8.3 percentage points (10,000 question resamples with NumPy default_rng seed 20). This small sample does not establish superiority. Fusion missed all references on 21 and returned partial evidence on 12.

## Method and limitations

- All 40 structured files, 13,732 records, 720 empty after trimming. Rank all 13,012 nonempty records including duplicates. Exact repeated texts share embeddings only. Titles and short fragments remain candidates.
- BM25 uses casefolded word tokens, distinct query terms, k1 1.2, b 0.75 and positive matches. Dense uses the application's local Nomic embedding adapter with query and document prefixes. Split into consecutive 1,200-character chunks, sum unit vectors and normalize per record. 12,581 distinct texts yielded 13,592 chunks. Long-passage pooling may dilute short obligations.
- Combine top 100 each with equal reciprocal rank weights and constant 60. Corpus order breaks ties. Offline indexing took about 33 minutes. Single warm run per query on this machine. Fusion timing includes both serial searches. Timings include local query embedding and exclude index building. System load can affect timing.
- This isolates retrieval on supplied passages. It bypasses the app's single-policy candidate filters and 1,200-window cap. It does not measure PDF ingestion, legal reasoning, citation validity or end-to-end policy review. No generative LLM or model-callable checks.
- [Rankings and timings](obli-results.jsonl) and [110 incomplete arm results](obli-misses.jsonl) use identifiers only. The source text, embeddings and full dataset remain local. No license was identified in the pinned checkout. Resolve reuse rights before any product integration.
- Separate audit reassembled cached vectors, recomputed lexical scores and rank fusion, replayed dense scores from the same cached vectors, and matched every top five, missing-reference list and aggregate recall. It does not independently verify provider output. All 54 recovery checks passed. Legacy integration tests were outside this run.

## Reproduce

Use a fresh worktree and the project Python environment with NumPy, one OpenBLAS thread, local Ollama and the Nomic digest pinned in obli.py. Clone the upstream repository into downloads/obli and check out the exact revision linked above. Set REVIEW_PORT if needed. Run these commands from the root.

1. python -m benchmark.obli_index
2. For a new run, move the archived obli-results.jsonl and obli-misses.jsonl to a separate local comparison directory first. The runner refuses to overwrite results. Run python -m benchmark.obli.
3. Run python -m benchmark.obli_audit --write to create the new misses file. Run python -m benchmark.obli_audit to verify it. Compare rankings separately from latency.
4. To score archived results without inference, run python -c "from benchmark.obli import score; score()" with the pinned dataset present.

Next investigate multi-passage misses on development examples, then freeze a candidate before evaluating fresh questions.
