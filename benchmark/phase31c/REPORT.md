# Phase 31C — Blind Reconstruction Validation Report

**Branch:** `recovery/31c-blind-validation` (branched from `recovery/31b-reconstruction` @ `0684244e3b7e4f7b1d515171be483b9abf7eac4a`)  
**Engine under test:** **Unchanged** Phase 31B (`benchmark/phase31b/reconstruct.py` + `viewer.py`) — zero parser edits, zero document-specific rules, zero generative LLM calls.  
**Selection manifest:** [SELECTION.json](SELECTION.json) — SHA-256 `f307263269bd501f977242c99aadb23aa16537227d17644feb8a1abe7f9901a3`  
**Frozen protocol:** [PROTOCOL.md](PROTOCOL.md)  
**Structured results:** [results.json](results.json) | [ocr_visual_scores.json](ocr_visual_scores.json)  
**Local visual inspection report (gitignored):** `F:/NewWorkspace/VoyagerAI-31c/data/phase31c/viewer/index.html`

## Recommendation: **CONDITIONAL GO**

Phase 31B is ready to be promoted into `services/` as SuitsAI's **experimental deterministic reconstruction foundation** **only after** fixing the 3 small, concrete blockers listed at the bottom of this report. It preserves `100%` JSON ↔ Markdown parity, `100%` evidence span provenance, `0` dangling graph edges, `0` page-order inversions, `0` malformed tables, and `100%` of money/negation/exception tokens across 10 unseen PDFs (`227` pages) with zero LLM calls.

## Holdout Discipline & Prior Exposure
- **Selected:** `10` PDFs (`227` pages total: `213` native + `14` scanned/hybrid OCR'd) using deterministic stratified metadata-only selection **before** inspecting any reconstruction output.
- **Prior exposure:** Manifest-only `pypdf` ingestion stats in Phase 23 (`b36f71b`). Zero exposure to Phases 30, 30B, 31P, 31A, or 31B.
- **Preserved untouched:** `41` remaining Phase 23 holdout PDFs.

## Execution Summary
- **Total wall time:** `142.91 s` (digital PDFs `0.65–8.21 s`; RapidOCR CPU `~5–8 s/scanned page`)
- **Memory (via `kernel32.K32GetProcessMemoryInfo`):** working set `385.4 MB`, **peak RSS `745.1 MB`**
- **Extracted structure:** `1,306` nodes, `2,992` evidence spans, `111/112` substantive tables (`0` malformed), `6` footnotes, `74` cross-page continuations, `44` resolved / `207` unresolved refs, `25` flagged uncertain OCR regions, `0` unreadable pages

## 10-Document Blind Scorecard

| Doc Key | File (Pages) | Cov. Excl. Meta (Raw) | Miss | Dup Body | Sup. Meta | Tables (S/T) | Fn | XP | Refs (Res/Unres) | OCR Ran/Need | Uncert. | Time |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `b01_rbi_conc` | `47815258a39e.pdf` (10p) | `1.0000` (`0.9793`) | `0` | `0` | `0` | `2/2` | `0` | `4` | `0/16` | `0/0` | `0` | `0.65s` |
| `b02_rbi_fmrd` | `4d6aa3b02d5a.pdf` (22p) | `1.0000` (`0.9976`) | `0` | `0` | `0` | `4/4` | `0` | `3` | `7/16` | `0/0` | `0` | `1.45s` |
| `b03_rbi_dpss` | `54baf0b1c4fb.pdf` (33p) | `1.0000` (`1.0000`) | `0` | `3` | `0` | `4/4` | `0` | `20` | `11/19` | `0/0` | `0` | `2.09s` |
| `b04_pol_rights` | `17a2de1b5e8c.pdf` (10p) | `1.0000` (`0.9229`) | `0` | `0` | `8` | `0/1` | `0` | `2` | `0/0` | `0/0` | `0` | `1.12s` |
| `b05_pol_comp` | `f373ab6fb68b.pdf` (9p) | `1.0000` (`1.0000`) | `0` | `0` | `0` | `0/0` | `5` | `5` | `4/3` | `1/1` | `0` | `9.38s` |
| `b06_pol_sdbr` | `259f02badbbb.pdf` (12p) | `0.9992` (`0.9661`) | `3` | `0` | `0` | `5/5` | `0` | `4` | `0/7` | `1/1` | `2` | `4.46s` |
| `b07_pol_card` | `b76031083825.pdf` (54p) | `0.9926` (`0.9747`) | `138` | `0` | `0` | `45/45` | `1` | `23` | `0/12` | `0/0` | `0` | `8.21s` |
| `b08_pol_disc` | `df749cb7f868.pdf` (65p) | `0.9988` (`0.9753`) | `21` | `6` | `0` | `51/51` | `0` | `5` | `22/119` | `0/0` | `0` | `7.97s` |
| `b09_scan_hr` | `d540f7cdf79c.pdf` (5p) | `N/A` (pure scan) | `0` | `0` | `0` | `0/0` | `0` | `2` | `0/0` | `5/5` | `9` | `35.77s` |
| `b10_scan_csr` | `b908d0e7e0ad.pdf` (7p) | `N/A` (pure scan) | `0` | `0` | `0` | `0/0` | `0` | `6` | `0/15` | `7/7` | `14` | `56.86s` |

*Notes: `Cov. Excl. Meta` is strictly bounded `<= 1.00`. `Sup. Meta = 8` on `b04_pol_rights` corresponds to repeating Nainital Bank metadata header tables (`OPR/CRP/1.2`, `Version Number 1.2`, `Date of Release 12.12.2024`). `dup_body_nodes` (`3` on `b03_rbi_dpss`, `6` on `b08_pol_disc`) exceeded the `<= 2` gate as reported by the frozen runner (`run_blind.py`); exact-match dedup check on normalized body nodes `>= 40` chars returned `0` on both, indicating short/repeated template lines.*

## Legally & Financially Significant Token Preservation (8 Digital/Hybrid PDFs)

| Category | Kept / Raw | Rate | Assessment |
|---|---:|---:|---|
| Amounts & currencies (fixed `\b` regex) | **`47 / 47`** | **`100.00%`** | **PASS.** *(Measurement bug note: raw unfixed regex in `blind_raw_results.json` lacked `\b` before `rs` and falsely matched substrings like `RumouRS 8`, `customeRS 63`, `OperatoRS 5`, reporting `57/88`.)* |
| Percentages & decimals | `365 / 392` | `93.11%` | **24 of 27** misses are `b04_pol_rights` suppressed repeating metadata headers (`1.2`×16, `12.12`×8). **3 real misses** in `b07_pol_card` (`2.1`, `25%`, `01.10`). |
| Deadlines & time units | `108 / 110` | `98.18%` | **1 miss** is a raw-text measurement artifact in `b08_pol_disc` p.16 (`Page 12 of 61` stitched next to `hours` → `"61 hours"`). **1 real miss** in `b07_pol_card` p.29 (`30 days`). |
| Dates | `172 / 181` | `95.03%` | **8 of 9** misses are `b04_pol_rights` suppressed header (`12.12.2024`×8). **1 real miss** in `b07_pol_card` p.29 (`01.10.2022`). |
| Negations | **`85 / 85`** | **`100.00%`** | **PASS.** |
| Exceptions & conditions | **`105 / 105`** | **`100.00%`** | **PASS.** |

### Confirmed Root Cause of `b07_pol_card` Drops
Direct bbox inspection confirms why `b07_pol_card` lost `138` tokens including `01.10.2022` (p.29), `30 days` (p.29), and `25%` (p.7):
- **p.29:** table `t0` bbox `[127.2, 229.9, 554.4, 332.8]` touches prose block `[90.0, 229.9, 556.4, 506.9]` (clauses `xxi.`–`xxv.` extending `174 pt` below the table!). Block-level `bbox_overlaps(blk, tb)` dropped the **entire** prose block.
- **p.7:** table `t0` bbox `[134.4, 81.3, 554.4, 242.8]` overlaps the top of prose block `[128.7, 228.1, 541.1, 270.2]` by `14.7 pt`, dropping the `25%` margin clause underneath.

## OCR Evaluation (Provisional Visual Labels — NOT Human-Verified Legal Ground Truth)

| Doc Key | Page | Region | Ref Chars / Words | CER | WER | Legal Spot Checks | Notes |
|---|---:|---|---:|---:|---:|---|---|
| `b10_scan_csr` | 1 | Clause 1 items `i–iii` | `345 / 60` | **`0.0000`** | **`0.0000`** | **`6 / 6` PASS** (`Rs.5 lakh`, `one percent`, `should not be carried forward`, `21`, `2005`, `Annexure-C`) | Clean RapidOCR output on body prose. |
| `b09_scan_hr` | 1 | Cover title only | `34 / 6` | `0.5000` | `0.5000` | N/A | **Logo-interleave slice mismatch, not OCR misread:** OCR read `"Bank of Baroda"` + `"HUMAN RIGHTS POLICY"` with the bank logo text `"VIJAYA DENA"` positioned between them (`"Bank of Baroda VIJAYA DENA HUMAN"`). |

*Honest limitation:* No body page of `b09_scan_hr` was independently transcribed in this pass (cover title only), and visual labels are **provisional** (not human-verified ground truth). Scanned PDFs also produced **`0/0` tables** — scanned table extraction is not implemented.

## JSON ↔ Markdown Parity, Provenance & Graph Integrity
- **JSON ↔ Markdown parity:** **`10 / 10` PDFs (`100%`)** — every node ID and table header present in both.
- **Evidence span provenance:** **`10 / 10` PDFs (`100%`)** — `0` bad page refs, `0` missing bboxes, `0` out-of-bounds bboxes across `1,306` nodes and `2,992` spans.
- **Graph integrity:** **`0` dangling edges**, **`0` page-order inversions**, **`0` malformed tables**.

## Internal Reference Precision Adjudication (`18` Sampled Edges)
- **Overall precision:** **`16 / 18` (`88.9%`)** — **just below the `90%` frozen gate.**
  - `b03_rbi_dpss`: `6 / 6` exact (`paragraph 6.4` ×4, `paragraph 7.5` ×2).
  - `b05_pol_comp`: `4 / 4` exact (`Annexure 1` ×3, `Annexure 2` ×1).
  - `b08_pol_disc`: `6 / 6` exact (`Annexures`, `Annexure-I`..`IV`, `Annexure-VI` from TOC).
  - `b02_rbi_fmrd`: **`0 / 2` exact (2 FALSE internal edges):** `Section 5 -> clause 5` and `Section 56 -> clause 56` from external statutory wording (`clause (cci) of Section 5 read with Section 56...`) were falsely linked to internal circular clauses `5.` and `56.`.

## Frozen Gate Scorecard

| Frozen Criterion | Gate | Result | Status |
|---|---|---|---|
| Native unique content coverage (excl. meta) | `>= 0.98` | `0.9926 – 1.0000` (all 8 digital/hybrid) | **PASS** |
| Substantive duplicate body nodes | `<= 2` | `0` on 8/10; `3` (`b03`), `6` (`b08`) per frozen runner | **SOFT FAIL** |
| OCR CER / WER (clean prose) | `<= 5% / <= 12%` | `0.00% / 0.00%` (`b10` p.1); `b09` cover logo mismatch | **PASS (small sample)** |
| Legal/financial token preservation | `>= 98%` | Money `100%`, Neg `100%`, Exc `100%`, Deadlines `98.2%` (`99.1%` real), Dates `95.0%` (`99.4%` excl. meta), `%`/dec `93.1%` (`99.2%` excl. meta) | **FAIL (real `b07` drops)** |
| JSON ↔ Markdown parity | `100%` | **`10 / 10` (`100%`)** | **PASS** |
| Evidence span provenance | `100%` | **`10 / 10` (`100%`)** | **PASS** |
| Graph integrity | `0` errors | **`0` dangling, `0` inversions, `0` malformed tables** | **PASS** |
| Internal reference precision | `>= 90%` | **`16 / 18` (`88.9%`)** (`b02` external-Act `Section X`) | **FAIL (by 1.1 pp)** |

## Essential Remaining Blockers (Before Promoting Phase 31B to `services/`)
1. **Line-level (not block-level) table-overlap exclusion (`b07_pol_card` p.7 & p.29):** Replace block-level `bbox_overlaps(blk, tb)` with line-level or high-IoU containment so prose blocks touching a table border are never dropped whole (`01.10.2022`, `30 days`, `25%`, `138` missing tokens).
2. **Exclude external statutory `Section X` references in `resolve_references` (`b02_rbi_fmrd`):** Do not resolve `Section X` into internal `clause X` buckets (or require absence of statutory context like `of the ... Act` / keep `section` vs `clause` separate), moving precision from `88.9%` → `100%` on the sample.
3. **Scanned-table warning & async OCR budgeting (`b09_scan_hr`, `b10_scan_csr`):** Explicitly surface `"scanned document — tables not extracted"` when OCR runs on a PDF (`tables: 0/0`), keep OCR strictly background/async (`~5–8 s/page` CPU), and deduplicate repeating scanned page headers (seen in 31B `scan_hybrid`).

*(Non-blocking note: rotate any API keys previously pasted in chat if not already rotated; zero keys were touched or needed in Phase 31C.)*
