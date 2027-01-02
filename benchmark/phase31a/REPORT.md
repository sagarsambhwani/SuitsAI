# Phase 31A — Generalization and Reconstruction Audit Report

**Branch:** `recovery/31a-generalization` (from `recovery/31-proto-structured` @ `c7b71a688411adfb3beb2e9f271f2311edc3266e`)  
**`PRODUCT_BOARD.md` updated?** Yes (six-layer architectural direction appended; production vs. prototype status separated explicitly).  
**Production engine / Phase 30 / 30B / 31P untouched?** **Yes.** No second-pass loop, no new infrastructure, no graph DB, no deployment changes.

---

## Executive Summary

Testing the Phase 31 prototype on **3 additional diverse real-world pairs (including 2 completely unseen banks and a 69-page policy) + 2 scanned/difficult PDFs** proved two clear facts:

1. **The *architecture* generalizes strongly:** across all 3 unseen pairs, disjoint span IDs achieved **`100%` valid citations (`36/36` v1, `25/25` v2)**, **`0` role swaps**, **`0` truncations**, **`0` deterministic flags**, **`100.5%–106.4%` digital text coverage**, and **`100%` OCR-page detection (`18/18` pure scanned, `24/24` hybrid scanned)** — and caught real unseen cross-bank compliance gaps (e.g., RBI `suo moto` compensation vs. Nainital Bank requiring a complaint; RBI `76T(5)` `5 calendar days` payout vs. Nainital Bank's TAT table item 14!).
2. **The *prototype code* is NOT yet production-ready as-is:** our pre-change [OVERFITTING_AUDIT.md](OVERFITTING_AUDIT.md) confirmed hardcoded `target_labels` (`0` hits on both unseen Pair 1 and Pair 2!), **OCR execution is NOT implemented** (`0.000` coverage on pure scanned PDF), **repeating metadata header tables duplicate across pages** (`17` / `9` / `7`), and our `v2` test uncovered a **1,347-edge `Annex s`/`Annex I` substring fanout bug** in `RE_REF_ANNEX` on the 69-page policy!

---

## 1. Pre-Change Overfitting Audit Summary

Full line-by-line audit (completed before changing anything): [OVERFITTING_AUDIT.md](OVERFITTING_AUDIT.md).
- **HIGH (`pipeline.py`):** Hardcoded `target_labels = {'76C'..'76V'}`, `R-N036`, `'shall not levy any charges'` (**selected `0` clauses** on both unseen Pair 1 and Pair 2). RBI-specific examples in `EVAL_PROMPT` (`"5 calendar days vs 8 working days"`, `"90 days"`). Inconsistent `insufficient` rule between `COMPARE_PROMPT` and `EVAL_PROMPT`.
- **HIGH (`score_compare.py`):** Manually hardcoded `obl_map` strings and node IDs (`R-N041`, `P-N019`, etc.) — cannot generalize or prevent bias.
- **MEDIUM (`reconstruct.py`):** `DA\.\d+`, `Scenario\s*\d+:`, `updated:\s*[a-z]+\s+\d{4}`, `EBT s|t he`, `Customer (?:Right|Liability|Obligation)`, single-column `(y, x)` sort, over-eager prose-sentence table caption matching (`P-N022`), no OCR engine, no footnote node type.

---

## 2. Independent LLM-Free Reconstruction Audit (8 PDFs: `v1` vs `v2`)

Selection details & 40 reserved blind-holdout PDFs: [PAIRS.md](PAIRS.md).

| Tag | PDF (Pages, Exposure) | Cov. | Clauses (`v1 → v2`) | Tables | Cross-Page (`v1 → v2`) | Dup Nodes (`v1 → v2`) | Footnotes | Refs (`v1 → v2`) | OCR Det / True |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `pair1_rule` | `0ed79058` (9p, unseen, decimal `1.1`) | `1.064` | `32 → 32` | `4` | `2 → 2` | `0 → 0` | `0/0` | `21 → 8` | `0/0` |
| `pair1_policy` | `6132acb3` (15p, unseen, Nainital) | `1.024` | `26 → 26` | `19` | `0 → 0` | **`17 → 17`** | `0/0` | `0 → 5` | `0/0` |
| `pair2_rule` | `8ed427e1` (13p, unseen, amendment) | `1.012` | **`8 → 78`** | `2` | `8 → 5` | `0 → 0` | `0/0` | `5 → 7` | `0/0` |
| `pair2_policy` | `048d4ab7` (69p, unseen, Union Bank) | `1.005` | **`66 → 114`** | `50` | `9 → 9` | **`7 → 7`** | **`0/1`** | `28 → `**`1,347`** | `0/0` |
| `pair3_rule` | `198461da` (14p, **seen**, RBI EBT) | `1.008` | **`29 → 66`** | `2` | `9 → 7` | `0 → 0` | `1/1` | `25 → 120` | `0/0` |
| `pair3_policy` | `a2371067` (14p, unseen, Nainital) | `1.015` | `21 → 23` | `9` | `5 → 5` | **`9 → 9`** | `0/0` | `0 → 0` | `0/0` |
| `scan_pure` | `8a36b516` (18p, **pure scanned**) | **`0.000`** | **`0 → 0`** | `0` | `0 → 0` | `0 → 0` | `0/0` | `0 → 0` | **`18/18` (OCR MISSING!)** |
| `scan_hybrid` | `958e1a7a` (43p, **hybrid scanned**) | `0.996` | **`48 → 120`** | `1` | `9 → 7` | `0 → 8` | `1/1` | `8 → 42` | **`24/24` (OCR MISSING!)** |

**Verified standalone table caption fix (`v2` on BoB `774a81f55479.pdf`):** `P-N031` (p.6 blocking table) is now cleanly `'Table-1'` instead of falsely inheriting `"Table 3 of Annexure 1…"`.

**Explicit reconstruction failures:**
- **OCR NOT IMPLEMENTED (fail-closed gap):** Both scanned PDFs achieved `100%` page detection (`18/18`, `24/24`), yet **`scan_pure` extracted `0` chars / `0` clauses** and **`scan_hybrid` missed `24/43` scanned pages**.
- **Duplicate metadata header tables:** Nainital Bank (`pair1_policy` `dup=17`, `pair3_policy` `dup=9`) and Union Bank (`pair2_policy` `dup=7`) repeat metadata header tables on every page — not yet deduplicated/suppressed.
- **NEW BUG (`pair2_policy` `ref=1,347`):** `RE_REF_ANNEX` used substring matching (`rt in title.casefold()`), causing `'Annex I'` (`536`), `'Annex s'` (`494` from `"Annexes"`), and `'Annex V'` (`163`) to fan out across unrelated headings! Must use word-boundary exact label matching (`\b`).
- **Missing policy refs in `pair3_policy` (`0`):** Nainital's cross-ref style (`Annexure`, `Para`, `Clause`) wasn't linked in `pair3_policy`.
- **1 footnote dropped** in `pair2_policy` (`fn=0/1`).

---

## 3. End-to-End 3-Pair Pipeline Scorecard (`v1_baseline` vs. `v2_fixed`)

*Only the 3 approved fixes were applied between `v1` and `v2` (unified reasoner/evaluator verdict taxonomy keeping `insufficient` distinct from `gap`, generic sub-clause segmentation, standalone table caption association). A zero-leak generic modal selector (8 evenly spaced clauses/pair) bypassed the hardcoded `target_labels` strictly for cross-pair measurement.*

| Pair | Hardcoded `31p` Hits | Findings (`v1 → v2`) | Proposed Status (`v1 → v2`) | Valid IDs (`R/P`) | `det_flags` | Evaluator Supported (`v1 → v2`) | Time `cmp+eval` (`v1 → v2`) | Tokens in/out/rs (`v2`) |
|---|---:|---:|---|---|---:|---:|---:|---|
| **Pair 1** (`DPSS 484` vs Nainital Comp.) | **`0`** | `8 → 8` | `{insuff:6, gap:2}` → `{insuff:7, gap:1}` | `100%` / `100%` | `0` | **`1/8 → 8/8`** | `17.6s → 19.1s` | — |
| **Pair 2** (`DOR 339` vs Union Disc.) | **`0`** | `15 → 8` | `{insuff:15}` → `{insuff:8}` | `100%` / `100%` | `0` | **`4/15 → 8/8`** | `28.4s → 18.4s` | — |
| **Pair 3** (`RBI EBT` vs Nainital Prot.) | `18` | `13 → 9` | `{insuff:10, align:2, gap:1}` → `{insuff:5, align:1, gap:3}` | `100%` / `100%` | `0` | **`4/13 → 9/9`** | `24.9s → 21.0s` | — |
| **Total (Gemini Flash Lite)** | `0, 0, 18` | `36 → 25` | `gap:3→4`, `align:2→1`, `insuff:31→20` | **`36/36 → 25/25`** | **`0 → 0`** | **`9/36 (25%) → 25/25 (100%)`** | `70.9s → 58.5s` | see `results.json` |

### Groq `openai/gpt-oss-120b` Matched Subset (6 Calls per Variant)
- **`v1_baseline`:** `6/6` `stop` (`0.46–1.50s`), `0` `429`s, **`8/8` valid `R-*`/`P-*` IDs**, `0` det flags. Returned **`[]`** on boilerplate/titles (`pair1 1`, `pair1 3`, `pair3 4`), `1` `insufficient` on `33A`, `6` on `R-N014`, `1` on `4(20C)`.
- **`v2_fixed`:** `6/6` `stop` (`0.44–0.75s`), `0` `429`s, **`2/2` valid `R-*`/`P-*` IDs**, `0` det flags. Returned **`[]`** on **all 4 title/boilerplate sub-clauses** (`pair1 1.1`, `pair1 3.2`, `pair2 3(1)`, `pair3 3(1)`!), `1` `insufficient` on `pair2 3(5)`, `1` `aligned` on `pair3 4(10D)`.

---

## 4. Representative Wins & Failures (Honest Assessment)

**Do NOT equate `100%` valid span IDs with correct evidence, or `25/25` evaluator approval with legal correctness.**

### Representative Real Wins
- **Unseen Pair 1 (`4.8` vs. Nainital Comp. Policy):** Caught genuine cross-bank gap — RBI requires **`suo moto` compensation** without waiting for a customer claim, whereas Nainital Bank requires *"receipt of any complaint from the customer"*.
- **Unseen Pair 3 (`76T(b)` & `76T(5)` vs. Nainital Prot. Policy):** Sub-clause segmentation isolated `76T(b)` (`5 cal days` vs. **`7 working days`**) and `76T(5)` (`5 cal days` payout vs. **TAT table item 14**), both missed as separate findings in Phase 31P!
- **Pair 1 `v1` evaluator catch (`4.6`):** Rejected a false `gap` proposed on the `"R"` day definition.
- **Pair 2 (Governance vs. Union Disclosure Policy):** Properly abstained (`15/15` `v1`, `8/8` `v2` `insufficient`) instead of inventing false conflicts against an unrelated policy.

### Representative Real Failures / Yellow Flags
- **Generic selector noise + evaluator rubber-stamping (`v2` `25/25` = `100%` supported!):** Because our generic modal selector included title/savings clauses (`"1.1. These Directions shall be called…"`, `"8.1. Notwithstanding such repeal…"`, `"3(1) These Directions shall be called…"`), Gemini Flash Lite emitted `insufficient` findings on non-duties **and the evaluator approved all `25/25` (`0` `uncertain`, `0` `rejected`)**. By contrast, **Groq `gpt-oss-120b` properly returned `[]` on all 4 of those clauses!**
- **Cross-clause contradiction in `v1` Pair 3 (`4(20C)`):** Before sub-clause splitting, one giant span `R-S023` produced both `aligned` AND `insufficient` for `4(20C)`.
- **Unfiltered `pair2_policy` metadata & `Annex s` / `Annex I` ref fanout:** `1,347` bogus `REFERENCES` edges on the 69-page PDF.
- **Pure/hybrid scanned PDFs (`8a36b516`, `958e1a7a`):** Zero text extracted from `42` detected scanned pages (`OCR` missing).

---

## 5. Production Readiness Recommendation

| Component | Status | Recommendation |
|---|---|---|
| **Disjoint span IDs (`R-*`/`P-*`) + server-side text slicing** | **Ready** (`100%` across 4 pairs, Gemini + Groq) | Move into `services/` as the canonical grounding contract. |
| **Deterministic `pymupdf` table extraction + standalone captions + OCR triage detector** | **Ready (with 2 small fixes)** | Add repeating metadata-table dedup + word-boundary `REFERENCES` matching before migrating to `services/structure`. |
| **Generic sub-clause segmentation (`(1)`, `(a)`, `1.1`)** | **Mostly ready** | Move in with parent-child `CONTAINS` tests; filter short titles/savings/recitals before compare. |
| **Unified `gap` / `aligned` / `insufficient` taxonomy** | **Ready** | Keep absence of evidence (`insufficient`) distinct from confirmed `gap`. |
| **OCR execution** | **NOT ready (missing)** | Implement selective OCR (only for `ocr_needed_pages`) before promising scanned-PDF support. |
| **Independent evaluator (same-family Gemini Flash Lite)** | **NOT ready as final gate** | `100%` approval rate in `v2` proves same-family Flash Lite can rubber-stamp; test **cross-family evaluator (`gpt-oss-120b` checking Gemini!)** + second pass in Phase 31B/34. |
| **Reference graph (`RE_REF_ANNEX`)** | **NOT ready** | Fix substring bug causing `1,347` fanout edges (`Annex s` / `Annex I`). |
| **Generic clause filter (skipping titles/recitals/definitions)** | **NOT ready** | Add non-duty exclusion before Layer 4 (note Groq `gpt-oss-120b` handled this far better than Gemini Flash Lite). |

## Files Committed (`benchmark/phase31a/`)
- [OVERFITTING_AUDIT.md](OVERFITTING_AUDIT.md), [PAIRS.md](PAIRS.md), [REPORT.md](REPORT.md), [results.json](results.json)
- [audit_reconstruction.py](audit_reconstruction.py), [eval_pairs.py](eval_pairs.py), [reconstruct_v2.py](reconstruct_v2.py)
- Local gitignored artifacts: `data/phase31a/{recon_baseline,recon_fixed,reconstruction_audit_*,eval_v1_baseline.json,eval_v2_fixed.json}`
