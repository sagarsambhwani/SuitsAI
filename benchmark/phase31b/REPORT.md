# Phase 31B — Document Reconstruction Foundation Report

**Branch:** `recovery/31b-reconstruction` (from `recovery/31a-generalization` @ `fc4318518f9c2b9449f17b50250f5bf3c6fc1aa3`)  
**Scope:** General-purpose, LLM-free document reconstruction + selective local OCR (`RapidOCR` `PP-OCRv6` already cached in `.venv`) + exact reference graph + 3 reusable artifacts per document + local side-by-side HTML visual inspector.  
**Zero generative LLM calls. Zero new dependencies. Zero reasoning/evaluator/frontend/cloud/infra changes.**  
**Unit tests:** `benchmark/phase31b/test_reconstruction.py` — **`4 / 4` passed (`0.28s`)**.

---

## Executive Summary

1. **Zero document-specific assumptions:** removed `DA\.`, `Scenario`, `updated:`, `EBT s|t he`, `Customer Right`, hardcoded paths, and hardcoded clause lists from the active reconstruction engine (`benchmark/phase31b/reconstruct.py`).
2. **Selective local OCR working offline (zero downloads, zero cost):** reused existing `services/extraction/models.py` `RapidOCR` (`3.10.1`, `onnxruntime` `1.32.0`, `PP-OCRv6_det_small` / `PP-OCRv6_rec_small`, `150 DPI`).
   - **`scan_pure` (`8a36b516`, 18p):** **`18/18` pages OCR'd** (`142.6s`, `31` low-confidence/empty regions flagged, **`CER = 2.38%`, `WER = 8.89%`** on independently visually transcribed clause `1.3`).
   - **`scan_hybrid` (`958e1a7a`, 43p):** **`24/24` scanned pages OCR'd** (`160.2s`, `5` low-confidence regions flagged, **`CER = 1.60%`, `WER = 3.80%`** on independently visually transcribed clause `1.2`), keeping the `19` native pages untouched (`cov = 0.9913`, zero duplicate OCR + native text).
3. **Structural graph bugs fixed:**
   - **`pair2_policy` (69p) `Annex s`/`Annex I` fanout fixed:** **`1,347` bogus edges → `23` exact resolved refs** (`118` honestly marked `unresolved`: `114` `not_found`, `4` `ambiguous`).
   - **`pair1_policy` (Nainital) metadata-table dedup:** **`14` repeating metadata header tables suppressed** (1st kept and tagged `is_metadata_header=True`), cutting `dupN` from **`17 → 2`**.
   - **`pair3_policy` (Nainital):** **`0 → 7` exact resolved refs**, `0` unresolved, `cov = 1.0000`, `miss = 0`.
   - **`0` dangling edges and `0` page-order inversions across all `8` documents (`195` pages).**
4. **Local visual inspection report generated:** `F:/NewWorkspace/VoyagerAI-31b/data/phase31b/viewer/index.html` (`1,049 KB`, `195` rendered PNG pages, zero external CDN).

---

## 1. Scorecard — All 8 Phase 31A Documents (LLM-Free)

Source: [results.json](results.json). *Unique native token coverage uses multiset `min(raw, recon) / raw` — strictly bounded in `[0.0, 1.0]`, never exceeds `100%`.*

| Doc Key | File (Pages, Status) | Native Cov. (`≤1.0`) | Missing Native Tokens | Suppressed Meta / Lines | Dup Body Nodes | Tables (Subst./Total) | Footnotes | Cross-Page | Refs (Res./Unres.) | OCR Ran / Needed | Uncert. Regions | Time (OCR) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `pair1_rule` | `0ed79058` (9p, unseen) | **`1.0000`** | `0` | `0 / 0` | `0` | `4 / 4` | `0` | `2` | `2 / 4` | `0 / 0` | `0` | `1.34s` (`0s`) |
| `pair1_policy` | `6132acb3` (15p, unseen) | `0.9334` | `361`¹ | **`14 / 14`** | **`2`** (was 17) | `4 / 5` | `0` | `7` | `0 / 2` | `0 / 0` | `0` | `2.27s` (`0s`) |
| `pair2_rule` | `8ed427e1` (13p, unseen) | `0.9989` | `4` | `0 / 12` | `0` | `2 / 2` | `0` | `6` | `6 / 18` | `0 / 0` | `0` | `1.03s` (`0s`) |
| `pair2_policy` | `048d4ab7` (69p, unseen) | `0.9537` | `806`¹ | `0 / 135` | `7` | `50 / 50` | `0` | `10` | **`23 / 118`** (was 1,347!) | `0 / 0` | `0` | `9.03s` (`0s`) |
| `pair3_rule` | `198461da` (14p, seen) | `0.9987` | `5` | `0 / 13` | `0` | `2 / 2` | **`1`** | `7` | `8 / 24` | `0 / 0` | `0` | `1.07s` (`0s`) |
| `pair3_policy` | `a2371067` (14p, unseen) | **`1.0000`** | `0` | `0 / 0` | `6` | `9 / 9` | `0` | `5` | **`7 / 0`** (was 0) | `0 / 0` | `0` | `1.57s` (`0s`) |
| `scan_pure` | `8a36b516` (18p, **scanned**) | N/A² | N/A² | `0 / 0` | `0` | `0 / 0` | `0` | `8` | `0 / 8` | **`18 / 18`** | `31` | `145.0s` (`142.6s`) |
| `scan_hybrid` | `958e1a7a` (43p, **hybrid**) | `0.9913` | `66`¹ | `0 / 19` | `21` | `1 / 1` | **`1`** | `33` | `0 / 75` | **`24 / 24`** | `5` | `164.7s` (`160.2s`) |

- ¹ Missing native tokens on `pair1_policy` (`361`), `pair2_policy` (`806`), and `scan_hybrid` (`66`) are primarily accounted for by intentionally suppressed repeating margin lines (`14`, `135`, `19`) and suppressed repeating metadata header tables (`14` in `pair1_policy`).
- ² `scan_pure` has `0` native embedded text chars, so native coverage denominator is `0` (`None`) — **OCR accuracy is measured separately below**, never treated as `100%` just because OCR ran.
- **Total wall time (all 8 PDFs + 42 OCR pages + 195 PNG thumbnails + HTML viewer):** **`341.1s` (`5m 41s`)**.
- **Peak RSS memory:** *Not captured* (`ctypes.windll.psapi` returned `None` inside this script; will switch to `psutil` or `Get-Process` sampling in the next phase — not estimated or invented).
- **Structural integrity:** `dangling_edges = 0` and `page_order_inversions = 0` across **all 8 documents**.

---

## 2. Independent OCR Accuracy (Visual Transcriptions of Rendered 150 DPI PNGs)

| Doc Key | Page | Region | Ref Chars / Words | CER | WER | Observation |
|---|---:|---|---:|---:|---:|---|
| `scan_pure` | 1 | Clause `1.3` (`1.3.1`, `1.3.2`) | `294` / `45` | **`2.38%`** | **`8.89%`** | Preserved nested numbering; faithfully kept `"ensurethat"` from the scan's tight kerning. |
| `scan_hybrid` | 20 | Clause `1.2` (items `a–f`) | `500` / `79` | **`1.60%`** | **`3.80%`** | Clean English list reconstruction; Devanagari header logo region was flagged low-confidence (`min_conf < 0.70`). |

Ground-truth transcriptions: [ocr_ground_truth.json](ocr_ground_truth.json). *(Note: sample size is 2 regions; broader table/numeric/hand-stamped-seal OCR evaluation remains open.)*

---

## 3. Three Reusable Artifacts per Document

Stored under gitignored `data/phase31b/artifacts/{doc_key}-{sha256[:12]}/`:
1. **`canonical.json`** — full nodes, spans (`{doc_key}:S###`), dual **`original_text`** and normalized **`text`**, page coordinates (`bbox`), `method` (`native_text` / `native_table` / `rapidocr` / `hybrid_native_plus_rapidocr`), `ocr_confidence`, `uncertain_regions`, `suppressed_metadata_tables`, `suppressed_margin_lines`, `unresolved_references`, `pages_meta`.
2. **`document.md`** — derived human-readable hierarchical Markdown with page tags, OCR confidence badges, metadata tags, Markdown tables, and footnotes.
3. **`graph.json`** — lightweight JSON structural graph (`nodes`, `edges`: `CONTAINS`, `CONTINUES_ON`, `REFERENCES`, `HAS_FOOTNOTE`, plus `unresolved_references`).

---

## 4. Visual Inspection Report (Local Only)

- **File:** `F:/NewWorkspace/VoyagerAI-31b/data/phase31b/viewer/index.html` (`1,049.1 KB`, sibling `pages/` with `195` PNGs, zero external CDN or server required).
- **Features:** document selector across all 8 PDFs, `Prev`/`Next`/dropdown/keyboard `←`/`→` page navigation, clickable hierarchy sidebar, LEFT original rendered PDF page with bbox overlays (cyan=table, yellow=OCR, red=low-confidence uncertain), RIGHT reconstructed Markdown/tables/footnotes/OCR confidence badges/unresolved-ref and unreadable warnings, click-to-highlight sync between left bbox and right card.

---

## 5. Representative Failures & Remaining Limitations

1. **OCR table structure & seals:** `RapidOCR` recovers plain text blocks (`CER 1.6–2.4%`) on scanned pages, **but does not reconstruct tables on scanned pages** (`scan_pure` `tables: 0/0`), and ink stamps / Devanagari headers trigger low-confidence flags (`31` uncertain regions in `scan_pure`, including 1 genuinely empty/blank page).
2. **`scan_hybrid` `dupN=21`:** repeating text headers inside the 24 OCR'd pages weren't suppressed because OCR'd pages run after native header detection.
3. **Unresolved external vs. internal references:** `pair2_policy` (`114` `not_found`) and `scan_hybrid` (`44` `not_found`, `31` `ambiguous`) include references to external Acts/LODR circulars and duplicate sub-clause labels — safely kept unresolved (zero fabricated edges), though separating external citations from missing internal links will reduce noise.
4. **No OCR speed optimization yet:** `RapidOCR` CPU takes `~6.7–7.9s/page` (`~5 min` for `42` scanned pages). Acceptable for offline/background jobs; too slow for synchronous interactive upload.
5. **Dual-column native reading order & footnotes:** `pair2_policy` still reports `0` detected footnote nodes (`fn=0/1` in 31A probe), and multi-column reading order wasn't needed on these 8 single-column policies but remains untested on true 2-column circulars.
6. **Peak RSS metric:** `ctypes.windll.psapi` returned `None` in this run; needs proper `psutil`/process sampling next phase.

---

## 6. Reserved Holdouts & Next Phase Gate

- All **40 reserved unseen Phase 23 PDFs** listed in [PAIRS.md](../phase31a/PAIRS.md) remain **untouched** for future blind testing.
- **No LLM reasoning, evaluator, second-pass, vector DB, cloud, or deployment changes** were made in Phase 31B.
- **Committed files (`benchmark/phase31b/`):** [reconstruct.py](reconstruct.py), [viewer.py](viewer.py), [evaluate.py](evaluate.py), [test_reconstruction.py](test_reconstruction.py), [ocr_ground_truth.json](ocr_ground_truth.json), [results.json](results.json), [REPORT.md](REPORT.md).
- **Local gitignored outputs:** `data/phase31b/{artifacts,viewer,sample_pngs}/`.
