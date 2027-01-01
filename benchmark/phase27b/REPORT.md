# Phase 27B | Coverage before reasoning

**Keep this as an offline candidate generator.** Dropping keyword exclusion recovered 302 text blocks on five readable PDFs. Including adjacent page context nearly doubled the text volume relative to the filtered baseline. Whether that improves actual obligation extraction is untested.

The review app starts with selected spans and uses scope.candidates for policy search. This benchmark compares the older documents.obligations helper with alternatives for a future automatic path. No changes to live review, models or citation rules.

## Independent PDF probes

The [protocol](PROTOCOL.md) and [selector](selector.py) were committed before sourcing. The [manifest](manifest.json) was committed before scoring. Seven public PDFs downloaded. We excluded Chase because its URL appeared in a previous holdout. Six remained, totalling 134 pages. The history check covered 467 prior PDF files in local download folders and the tracked Phase 27A benchmark tree. File hashes and URLs do not rule out related editions or reused clauses. Other download attempts that did not yield a PDF are listed in [sources](sources.json) outside the manifest.

| Source | Reference blocks | Matched in reader | Filtered | Every window | Page pairs retained / tested |
|---|---:|---:|---:|---:|---:|
| APRA CPS 230 | 127 | 75 | 68 | 75 | 7/12 |
| RBC FINCO | 9 | 4 | 1 | 4 | 1/4 |
| TD | 158 | 156 | 93 | 155 | 9/9 |
| Scotiabank | 34 | 10 | 6 | 10 | 0/4 |
| Wells Fargo | 504 | 494 | 264 | 490 | 51/59 |
| Bank of England | 369 | rejected | 0 | 0 | 0/40 |
| **All** | **1,201** | **739** | **432** | **734** | **68/128** |

The UK PDF was flagged as encrypted and rejected by the existing reader. It remains in the all-source denominator. Among readable PDFs, 93 of 832 blocks differed between PyMuPDF and the review reader after collapsing whitespace. This does not establish which reader was correct. Five matched blocks did not fit any window. Wells Fargo accounted for 226 of the 302 gains. Excluding it, coverage on the other readable PDFs rose from 168/328 to 244/328.

| Approach on readable PDFs | Blocks / 832 | Page boundaries / 88 | Candidates | Characters including overlap |
|---|---:|---:|---:|---:|
| Filtered | 432 | 0 | 430 | 386,946 |
| Every window | 734 | 0 | 812 | 689,689 |
| Every window plus page pairs | 734 | 68 | 900 | 772,322 |

Each pair preserves separate page coordinates. The 68 hits show availability of neighboring text. Headers, footers and unrelated paragraphs can be present. Twenty other boundaries failed the independent text match. No inference about continuity or legal duties is made. Character volume is a workload proxy.

## Regression and next decision

On the original synthetic controls, action coverage went from 14/17 to 17/17. Full-example coverage went from 13/17 to 16/17 and then 17/17 with paired pages. Negative examples forwarded increased from 3/4 to 4/4.

Retire these six PDFs from blind evaluation. Before adoption, use fresh independently labelled documents to measure complete duties, exception linkage, unsupported joins and effort under a fixed input budget. Include negative examples with unrelated content across a page break.

## Replay

Use the Phase 24 environment. Place each non-excluded PDF from the manifest under downloads using its key and the .pdf extension. The audit rejects changed bytes. Run these commands from the worktree root.

    python -m benchmark.phase27b.audit
    python -m pytest -q benchmark/phase27b

[Results by source](results.json) include the rejection, readable-only totals and separate regression totals. The original freeze script records the local history at selection time and is not required for replay.
