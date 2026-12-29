# Phase 23 · Original PDF ingestion and change detection

**The existing review pipeline did not demonstrate reliable change detection.** This isolated diagnostic uses the unchanged recovery code at 74211e6. It is not an assessment of any bank's compliance. No model training, prompt changes, production data, application changes or published demo updates.

## Ingestion

The [manifest](sources.json) records publisher URLs, file hashes, PDF creation metadata and page counts. File dates are screening signals only. The 20 RBI publications are a selected 2026 sample, not the complete RBI corpus. The 30 earlier bank documents have 2023–25 PDF metadata. The ten 2026 bank files include revision candidates, not ten independently validated before/after labels. Some cover other policy areas and serve only as parsing tests. Reused public sources, including Union's compensation policy, make this a diagnostic, not a blind benchmark.

| Group | Accepted | Pages accepted / total | Pages without automatic units | Nonspace characters in units |
|---|---:|---:|---:|---:|
| RBI |20/20|240/240|107|45.63%|
| Earlier bank files |25/30|591/685|50|73.92%|
| Later bank files |8/10|195/212|18|73.49%|
| All |53/60|1,026/1,137|175|68.31%|

Seven whole files failed the missing or unreadable page check. On accepted pages, pypdf 6.14.2 matched 99.04% of PyMuPDF 1.28.2 word occurrences using a page-local, case-insensitive multiset intersection. 37 accepted pages were below 95%. This excludes rejected PDFs and ignores order, table relationships, punctuation and shared extraction errors. Neither reader supplies human ground truth. The second reader logged PDF syntax warnings for the older Union document. The automatic unit metric counts characters covered by at least one selectable suggestion. Uncovered text can still appear in the manual page viewer.

## Comparison probes

[Replay](replay.jsonl) used the original local Nomic search, first candidate, citation verification, default Qwen comparison and existing scope gates. Six policy snapshots from four banks were probed with eight anchored topics from two RBI publications. All 48 attempts count, including different policy subjects, missing candidates and repeated failures from the same source. They are not 48 known violations. Manual evidence selection was not used to rescue the automated flow.

- Three June amendment clauses times six policies stopped before search. Pages 2–11 of the 14-page amendment produced no suggested units. The page-local splitter omits blocks over 1,400 characters. Paragraph 76R starts on page 7 and the five-calendar-day credit-card shadow reversal term continues on page 8. The [RBI amendment](https://rbi.org.in/scripts/NotificationUser.aspx?Id=13543&Mode=0) specifies transactions on or after January 1, 2027. This is a prospective test. The 2023–24 Union policy on page 20 and 2026–27 version on page 22 both contain a broader ten-working-day shadow credit term. They predate the June amendment and cannot validate its implementation. Scope and timing need expert review.
- Five payment topics times six policies yielded six empty searches and 24 insufficient findings. Four comparisons stopped before inference and the other 20 model opinions were unknown. No potential gap or matching-bounds finding was produced. The [December direction](https://rbidocs.rbi.org.in/rdocs/notification/PDFs/484MD241220269420711B02724BCAA0968EF562A3B5BD.PDF) splits the ATM compensation recipient across pages 3–4. The selected page 3 row ends mid-sentence. Check the transaction versus complaint clock separately.
- The [17 targeted text probes](trace.json) were selected after source inspection. Both readers recovered every anchor, 12 were present in a single suggested unit. This is a trace of selected facts, not a completeness estimate. No independent expert labels or verified post-amendment reference revisions were available. The system cannot currently demonstrate that a proposed policy change is correct.

## Reproduce

Use an isolated worktree. Store each manifest PDF under downloads/docs with the first 12 hex characters of its URL SHA-256 and a .pdf extension. The loader requires the exact recorded file hash. Use the repository dependencies and the reader versions above. Run python -m benchmark.phase23.audit for archived metrics. For new measurements preserve old outputs elsewhere first, run benchmark.phase23.ingestion, benchmark.phase23.trace and benchmark.phase23.replay as Python modules. Replay uses an in-memory database and a separate offline Ollama port. See [page metrics](ingestion.jsonl) and [probe code](replay.py).

Next preserve page-spanning clauses, attach table continuations to their headers and report uncovered regions explicitly. Recheck on the same PDFs for regression, then on independently reviewed unseen examples.
