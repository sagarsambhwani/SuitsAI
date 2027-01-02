# Phase 31C — Blind Reconstruction Validation Protocol (Frozen Pre-Run)

**Branch:** `recovery/31c-blind-validation` (from `recovery/31b-reconstruction` @ `0684244e3b7e4f7b1d515171be483b9abf7eac4a`)  
**Engine under test:** **Unchanged** `benchmark/phase31b/reconstruct.py` + `benchmark/phase31b/viewer.py`. Zero parser modifications, zero document-specific exceptions, zero generative LLM calls.

## Frozen Evaluation Criteria (GO / NO-GO Thresholds)

| Criterion | Target / Gate | Notes |
|---|---|---|
| **Native unique content coverage** (excl. documented suppressed margins/metadata) | `>= 0.98` per digital PDF | Strictly bounded `<= 1.00`. |
| **Substantive duplicate nodes** | `<= 2` per PDF (excl. legitimate repeated clauses) | Reported separately from suppressed metadata. |
| **OCR CER / WER** (independent visual transcriptions) | `CER <= 5%`, `WER <= 12%` on clean prose | Provisional visual labels — NOT human-verified legal ground truth. |
| **Legally/financially significant token preservation** | `>= 98%` for amounts/currencies, `%`/decimals, deadlines/time units, dates, negations, exceptions | Measured deterministically on native pages + visually on scanned samples. |
| **JSON ↔ Markdown parity** | `100%` of substantive nodes & tables present in both | Checked programmatically by node ID & table header/cell check. |
| **Evidence span provenance** | `100%` of spans trace to valid `page` (`1..N`) and bbox within page bounds | Checked programmatically across all spans. |
| **Structural graph integrity** | `0` dangling edges, `0` page-order inversions | Checked on every `graph.json`. |
| **Internal reference precision** (adjudicated sample) | `>= 90%` | Ambiguous/external kept unresolved (fail-closed). |
| **Multi-column reading order** | Zero major cross-column interleaving | Inspected explicitly on `b02_rbi_fmrd` and `b08_pol_disc`. |
| **Scanned-page tables** | Flagged honestly if absent | Known Phase 31B limitation. |

## Holdout Discipline
- **Selected:** `10` PDFs (`227` pages) in [SELECTION.json](SELECTION.json).
- **Prior exposure:** Manifest-only ingestion stats in Phase 23 (`b36f71b`, `pypdf`); zero exposure to Phases 30–31B.
- **Preserved untouched:** `41` remaining Phase 23 PDFs.
