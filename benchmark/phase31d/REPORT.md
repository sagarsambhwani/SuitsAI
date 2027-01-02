# Phase 31D — Document Reconstruction Service Integration Report

**Branch:** `recovery/31d-reconstruction-service` (from `recovery/31c-blind-validation` @ `d75e72c`)  
**Scope:** Promoted Phase 31B into reusable `services/reconstruction/`, fixed all 3 Phase 31C blockers generically, added SHA-256 + version + config local caching + CLI, reconciled holdout exposure ledger, and ran **post-fix regression checks** on all 18 already-exposed PDFs (`8` 31B + `10` 31C).  
**Frozen benchmarks untouched:** `benchmark/phase31b/*` and `benchmark/phase31c/*` remain completely unmodified.  
**Zero LLM calls. Zero new dependencies. Zero new holdout PDFs consumed. Deployed Phase 28 pipeline untouched.**

---

## 1. Reusable Service Interface (`services/reconstruction/`)

- **Engine:** [services/reconstruction/engine.py](../../services/reconstruction/engine.py) (`RECONSTRUCTION_VERSION = "1.0.0"`, `reconstruct_document`, `reconstruct_document_async`, `cache_identity`).
- **Viewer:** [services/reconstruction/viewer.py](../../services/reconstruction/viewer.py) (local side-by-side HTML inspector, zero CDN/server, displays warnings & dedup counts).
- **CLI:** [services/reconstruction/__main__.py](../../services/reconstruction/__main__.py):
  ```powershell
  python -m services.reconstruction path/to/doc.pdf [--out DIR] [--doc-key KEY] [--no-ocr] [--force] [--viewer]
  ```
- **Reused existing component:** `services/extraction/models.py` (`build("rapidocr")`) — zero new packages, offline CPU OCR.
- **Return payload:** `canonical` (`canonical.json`, schema 3), `markdown` (`document.md`), `graph` (`graph.json`), `evidence_spans` (flat provenance-bound list with `pages` + `bbox`), `quality` (`quality.json`), `warnings`, `unresolved_regions`, `artifact_dir`, `cache_hit`.
- **Caching:** Stored under local `data/reconstruction_cache/<pdf_sha16>-<cache_key12>/` using `SHA-256(pdf_bytes) + RECONSTRUCTION_VERSION + SHA-256(config)`. No extra DB or service.

### Three Generic Blockers Fixed
1. **Line-level table-overlap exclusion (`line_inside_table`):** Individual lines are skipped only when substantially inside a table cell (`overlap >= 0.60` or line center inside `tb`). Adjacent prose blocks touching table borders are flushed cleanly with tight per-run bboxes.
2. **External statutory reference separation (`resolve_references` + `is_external_statutory_ref`):** `section` is kept distinct from `clause`/`paragraph`, and statutory wording (`of the ... Act/Code/Rules/Regulations`, `read with ... of the ... Act`) is classified as `reason="external_reference"` in both `external_references` and `unresolved_references` instead of linking to internal clauses.
3. **Scanned-table warning, OCR header dedup & background OCR:** Emits `scanned_tables_not_extracted` whenever OCR runs with `0` OCR tables, deduplicates digit-normalized repeating OCR header/footer lines (`>= 3` pages, top/bottom band), and provides `reconstruct_document_async` (`asyncio.to_thread`) for non-blocking background execution.

---

## 2. Post-Fix Regression Results (**NOT Blind** — 18 Exposed PDFs, `422` Pages)

Source: [regression_results.json](regression_results.json). Wall time `572.01 s`, WS `291.2 MB`, Peak RSS `728.1 MB`.

### Targeted Blocker Verification

| Blocker Check | Before (Frozen 31B/31C) | After (31D Regression) | Status |
|---|---|---|---|
| `b07_pol_card` `01.10.2022` (p.29) | `1/2` (dropped) | **`2/2` (`has_01_10_2022_p29: true`)** | **FIXED** |
| `b07_pol_card` `30 days` (p.29) | `11/12` (dropped) | **`12/12` (`has_30_days_p29: true`)** | **FIXED** |
| `b07_pol_card` `25%` (p.7) | `4/5` (dropped) | **`5/5`** (`count_25pct: 5`) | **FIXED** |
| `b07_pol_card` `cov_raw_native` | `0.9747` | **`0.9836` (`+0.89 pp`)** | **FIXED** |
| `b07_pol_card` legal tokens (`$`/`%`/time/date/neg/exc) | drops in `%`, time, date | **`100%` across all 6 categories** | **FIXED** |
| `b02_rbi_fmrd` `Section 5` & `Section 56` | `2` FALSE internal links (`16/18` = `88.9%`) | **`0` false links** (`5/5` internal exact, `12` marked `external_reference`; sample `16/16` = **`100%`**) | **FIXED** |
| `scanned_tables_not_extracted` warning | absent | **Present on `6/6` OCR'd PDFs**, `0/12` digital PDFs | **FIXED** |
| `scan_hybrid` OCR margin dedup | `19` lines, `dupN=21` | **`80` lines dedup'd**, `dup_body_nodes=3` | **FIXED** |
| `b10_scan_csr` OCR margin dedup | `0` lines | **`88` repeating letterhead lines dedup'd** (`5/5` legal checks retained) | **FIXED** |
| `scan_pure` OCR margin dedup | `0` lines | **`12` lines dedup'd**, `dup_body_nodes=0` | **FIXED** |
| Cache reuse & invalidation (`b02_rbi_fmrd`) | N/A | Repeat `cache_hit=True`; `enable_ocr=False` `cache_hit=False` (distinct dir) | **PASS** |

### Full 18-Document Structural Summary

- **JSON ↔ Markdown parity:** **`18 / 18` (`100%`)**
- **Evidence span provenance:** **`18 / 18` (`100%`)**
- **Graph integrity:** **`0` dangling edges, `0` page-order inversions, `0` malformed tables** across all `18` PDFs.
- **Exact normalized body duplicates (`>= 40` chars):** `0` on `16/18` PDFs (`3` on `scan_hybrid`, `5` on `b04_pol_rights`).
- **31C 8-digital/hybrid legal token aggregates (post-fix regression):**
  - Amounts & currencies: **`47 / 47` (`100.0%`)**
  - Negations: **`81 / 81` (`100.0%`)**
  - Exceptions & conditions: **`132 / 132` (`100.0%`)**
  - Deadlines & time units: **`109 / 110` (`99.1%`)** *(only miss: `b08_pol_disc` p.16 `"61 hours"` footer-stitch artifact)*
  - Dates: **`85 / 93` (`91.4%`; `85 / 85 = 100.0%` excl. `8×` suppressed `b04_pol_rights` metadata header `12.12.2024`)**
  - Percentages & decimals: **`368 / 392` (`93.9%`; `368 / 368 = 100.0%` excl. `24×` suppressed `b04_pol_rights` metadata header `1.2`/`12.12`)**

### Notable Non-Blocker Regression Observations (Honest Reporting)
- **`pair1_rule` (`0ed790586208.pdf`) `deadlines_time_units` regex reported `16/21` (`5 days` ×3, `1 day` ×2):** Native token coverage is **`1.0000` (`missing_raw_tokens = 0`)**. Inspection confirms `pymupdf.find_tables()` splits borderless multi-line table cells (`"Auto-reversal within T + 5"` | `"days."`) across consecutive table rows in `pair1_rule:N041–N043`, breaking the contiguous `5 days` phrase regex while preserving every word token.
- **`scan_hybrid` (`958e1a7a4199.pdf`) `dates` reported `11/13`:** Both `"11th November 2024"` and `"31st December 2024"` appear on `p.19` (`scan_hybrid:N134`), while `p.18` lost a duplicate occurrence in the table/line split or footer check (`cov_raw_native = 0.9858`).
- **`b07_pol_card` `has_25pct_p7_a` phrase probe:** `count_25pct = 5/5` (all 5 occurrences preserved; the p.7 substring phrasing differed inside the Markdown table formatting).

---

## 3. Reconciled Holdout Exposure Ledger

Full ledger: [HOLDOUT_LEDGER.md](HOLDOUT_LEDGER.md) | [HOLDOUT_LEDGER.json](HOLDOUT_LEDGER.json).

- **Why 31B said `40` vs. 31C said `41`:** Phase 23 `sources.json` (`b36f71b`) has **`60`** manifest PDFs (`20` `rbi`, `30` `older`, `10` `later`). After **`9`** PDFs were seen in Phases `30`–`31B`, **`51`** remained untouched. However, `benchmark/phase31a/PAIRS.md` §3 accidentally listed only **`40`** of those `51` (omitting `11` manifest PDFs: `10` `older` + `1` `rbi`: `de9cb4a51487.pdf`). Phase 31C selected **`10`** from all **`51`** (`6` from `PAIRS.md`'s 40 + `4` from the 11 omitted), leaving **`41`** genuinely untouched manifest PDFs (`14` `rbi`, `20` `older`, `7` `later`).
- **Extra non-manifest files on disk:** `F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/` holds `120` PDFs (`60` manifest + `60` extra non-manifest files).
- **Phase 31D new holdouts consumed:** **`0`**.

---

## 4. Tests & Example Local Artifacts

- **Unit & existing pure-Python tests (in `VoyagerAI-phase24/.venv`, `--noconftest`):** **`19 / 19` passed (`5.43 s`)**:
  - `tests/test_reconstruction_service.py`: `5/5` (line-level table overlap, external statutory ref separation, OCR margin dedup, scanned-table warning, cache hit/invalidation/force/async).
  - `benchmark/phase31b/test_reconstruction.py`: `4/4`.
  - `tests/test_worker_poller.py`: `6/6`.
  - `tests/test_verification_engine.py`: `4/4`.
- **Skipped tests (environment limit):** FastAPI/DB tests (`test_api_endpoints.py`, `test_database.py`, `test_golden_evaluation_benchmark.py`, etc.) require `fastapi` and `greenlet`, which are not installed in the `VoyagerAI-phase24` OCR venv.
- **Example local artifacts (gitignored):**
  - CLI smoke test: `F:/NewWorkspace/VoyagerAI-31d/data/phase31d/cli_smoke/43cee8c9ba6d2bfb-f432a8fa63b7/{canonical.json,document.md,graph.json,quality.json,viewer/index.html}`
  - Regression HTML viewer (`b07_pol_card`, `b02_rbi_fmrd`, `b09_scan_hr`, `scan_hybrid`): `F:/NewWorkspace/VoyagerAI-31d/data/phase31d/viewer/index.html`

---

## 5. Remaining Limitations & Integration Readiness

- **Ready for integration into local worker / Layer 2–3 development** (deterministic, zero LLM, content-cached, provenance-bound, explicit warnings). Keep Phase 28 live until Layer 3–5 integration passes blind evaluation on the `41` untouched holdouts.
- **Known limits to track (non-blocking for service promotion):**
  1. **Borderless table cell row splitting** (`pymupdf.find_tables()` split `"T + 5"` / `"days."` across table rows in `pair1_rule`).
  2. **No scanned table extraction** (`b09`, `b10`, `scan_pure` flagged explicitly with `scanned_tables_not_extracted`).
  3. **CPU OCR latency** (`~5–13 s/scanned page`; `scan_pure` 18p `172s`, `scan_hybrid` 24p `177s`) — keep strictly async/background.
  4. **OCR cover/logo interleaving** (e.g., `b09_scan_hr` p.1 cover logo text).
  5. **No multi-column reading-order test fix yet** beyond existing `(y, x)` sorting.
  6. **API/DB test suite** not executed in the OCR venv (missing `fastapi`/`greenlet`).
