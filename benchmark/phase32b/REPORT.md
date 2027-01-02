# Phase 32B — Hierarchical Multi-Policy Retrieval Report

**Branch:** `recovery/32b-hierarchical-retrieval` (from `recovery/32a-impact-discovery` @ `2816bcc`)  
**Frozen baseline untouched:** `benchmark/phase32a/*` (`JUDGMENTS.json` SHA-256 `015cc365…`, `results.json`, `REPORT.md`), deployed Phase 28, and all **`41` remaining holdout PDFs** remain unmodified.  
**Zero generative LLM calls. Zero new deps/infra/embedding models. Zero manually tuned weights (pure RRF `1/(60+rank)`).**

---

## 1. Catalogue Fixes Applied

Source: [services/impact/catalogue.py](../../services/impact/catalogue.py).
- **Single-line cover-header institution extraction (fail-closed):** Eliminated all Phase 32A prose-fragment bugs:
  - `b04_pol_rights` & `pair3_policy` → **`THE NAINITAL BANK LIMITED`** (`cover_header`)
  - `b05_pol_comp` → **`DCB BANK`** (`cover_header`)
  - `b09_scan_hr` → **`Bank of Baroda`** (`cover_header`, cleaned from `"iE p Bank of Baroda"`)
  - `b07_pol_card`, `scan_pure`, `pair1_policy`, `b06_pol_sdbr`, `b08_pol_disc`, `b10_scan_csr`, `bob_prot_2023`, `pair2_policy`, `scan_hybrid` → **`unknown`** (0 bogus matches).
- **Policy version grouping (`policy_family`):** Automatically grouped **`family:disclosure_policy`: `['b08_pol_disc', 'pair2_policy']`** while keeping both individual versions, dates, and provenance intact (never assumes newest is legally applicable).

---

## 2. Before / After Scorecard (Frozen 32A Judgments, Equal Budgets)

Source: [results.json](results.json). Reused all `1,747` cached `nomic-embed-text:latest` policy node vectors (`23.44 s` wall time, WS `162.8 MB`, **Peak RSS `177.3 MB`**). *Provisional visual labels — NOT human-verified legal ground truth.*

| Method | Policy R@3 | Primary R@3 | Policy R@5 | Stage-1 Lost | Sec R@5 (Dir) | Sec R@10 (Dir) | Sec R@10 (`2k` tok) | Sec P@10 | **+ Graph Ctx** | **Combined (Dir+Ctx)** | Direct Tok | Total Tok | Latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **A. `bm25_flat`** | `6/12` (`50.0%`) | `4/8` (`50.0%`) | **`9/12` (`75.0%`)** | `11/49` | **`6/49` (`12.2%`)** | **`11/49` (`22.4%`)** | **`9/49` (`18.4%`)** | `11/90` (`12.2%`) | `0/49` | `11/49` (`22.4%`) | `3,187` | `3,187` | **`103.7 ms`** |
| **B. `semantic_flat`** | **`7/12` (`58.3%`)** | **`7/8` (`87.5%`)** | **`9/12` (`75.0%`)** | **`7/49`** | `5/49` (`10.2%`) | `9/49` (`18.4%`) | `6/49` (`12.2%`) | `9/90` (`10.0%`) | `0/49` | `9/49` (`18.4%`) | `2,954` | `2,954` | `205.6 ms` |
| **C. `two_stage`** | **`7/12` (`58.3%`)** | `6/8` (`75.0%`) | `8/12` (`66.7%`) | `9/49` | `5/49` (`10.2%`) | **`11/49` (`22.4%`)** | `8/49` (`16.3%`) | `11/90` (`12.2%`) | `0/49` | `11/49` (`22.4%`) | **`2,604`** | **`2,604`** | `193.7 ms` |
| **D. `two_stage_graph`** | **`7/12` (`58.3%`)** | `6/8` (`75.0%`) | `8/12` (`66.7%`) | `9/49` | `5/49` (`10.2%`) | **`11/49` (`22.4%`)** | `8/49` (`16.3%`) | `11/90` (`12.2%`) | **`+7/49` (`+14.3 pp`)** | **`18/49` (`36.7%`)** | **`2,604`** | `3,923` | `223.7 ms` |
| **E. `two_stage_global_recovery`** | **`7/12` (`58.3%`)** | `6/8` (`75.0%`) | `8/12` (`66.7%`) | `9/49` | `5/49` (`10.2%`) | `7/49` (`14.3%`) | `7/49` (`14.3%`) | `7/90` (`7.8%`) | **`+7/49`** | `14/49` (`28.6%`) | **`2,588`** | `3,918` | `200.6 ms` |

*Notes: `multi_policy_coverage_at_10` = **`3/9` (`33.3%`)** across all 5 methods. `complete_obligation_coverage` = **`0/9`** direct and with context (strict `target_secs <= retrieved` metric over 4–7 target sections spread across 2–3 policies inside a single `K=10` budget). Unlabeled top-5 candidates from `E` are recorded separately in `results.json` under `unlabeled_candidates_for_adjudication`.*

---

## 3. Key Findings & Representative Failures

1. **Separating `expanded_context` from direct ranking worked cleanly (`D. two_stage_graph`):**
   - Unlike Phase 32A's inline `hybrid_graph` (which dropped `Sec R@5` from `7/49 → 4/49`), `two_stage_graph` preserved **identical direct hits** to `two_stage` (`5/49` @5, `11/49` @10) while recovering **`+7/49 (+14.3 pp)` additional target sections** via bounded 1-hop structural context (`exception_sibling`, `footnote`, `referenced_table`, `parent_clause`, `subclause`) → **`18/49 (36.7%)` combined recall** (`+63.6%` relative vs. best flat baseline `11/49`).
   - *Honest token cost:* `expanded_context` adds `+1,319` tokens on average (`2,604 → 3,923` total). Direct retrieval alone used **18% fewer tokens** than `bm25_flat` (`2,604` vs `3,187`) while tying `Sec R@10` (`11/49`).
2. **Honest negative result — unconditional global recovery (`E`) hurt direct recall:**
   - Reserving 2 of 10 Stage-2 slots for out-of-Stage-1 policies dropped `Sec R@10` from **`11/49 → 7/49`** and recovered **`0/49`** target sections. Those 2 slots were better used on deeper ranks `#9–#10` inside already-matched policies. *Recommendation: trigger global recovery only when Stage-1 confidence is weak or finds `< 2` policies.*
3. **Representative failures / limits remaining:**
   - **Strict `2k`-token direct cap:** `bm25_flat` (`9/49`) slightly edged `two_stage` (`8/49`) and `semantic_flat` (`6/49`) because table/long-clause passages consume more of the budget.
   - **Stage-1 `policy_recall@5`:** `two_stage` RRF (`8/12`) lagged `semantic_flat` (`9/12`, `7/8` primary @3) slightly; adding `b04_pol_rights` (high-level rights phrasing vs. TAT wording) remains hard for both lexical and semantic Stage 1.
   - **`complete_obligation_coverage = 0/9`:** A single `K=10` total pool across 3 policies rarely holds every single provisional target section (4–7 per obligation) simultaneously; Layer 4 assessment should pass per-policy packages rather than one tiny combined `K=10` pool.
   - **Unlabeled relevant candidates:** Neighboring clauses (e.g., `pair1_policy:N047/N051/N052`, `scan_pure:N070/N071`) appear in top-5 and are logged in `results.json` for adjudication rather than modifying frozen `JUDGMENTS.json`.

---

## 4. Deliverables & Tests

- **Service code:** [services/impact/catalogue.py](../../services/impact/catalogue.py), [services/impact/hierarchical.py](../../services/impact/hierarchical.py), [services/impact/viewer.py](../../services/impact/viewer.py), [services/impact/__init__.py](../../services/impact/__init__.py).
- **Unit tests:** `tests/test_hierarchical_retrieval.py` + `tests/test_impact_discovery.py` + `tests/test_reconstruction_service.py` — **`10 / 10` passed (`1.14 s`)**.
- **Example reusable Layer 3 → Layer 4 evidence package (gitignored):** `F:/NewWorkspace/VoyagerAI-32b/data/phase32b/example_evidence_package.json` (`kind: "evidence_package_not_legal_verdict"`, `pair3_rule:N065`).
- **Local visual inspector (gitignored):** `F:/NewWorkspace/VoyagerAI-32b/data/phase32b/viewer/index.html` (3-column drill-down: Regulation/Obligations → Candidate policies + version siblings → Direct ranked sections + separate Expanded context).

---

## 5. Readiness Recommendation for LLM-Assisted Relevance Assessment (Phase 33)

**READY** to proceed with **evidence-grounded LLM relevance assessment** using **`two_stage_graph` (`D`)** (or `semantic_flat` Stage-1 + `two_stage_graph` Stage-2/context) feeding `build_evidence_package(...)`:
- Keep **`direct_evidence`** and **`expanded_context`** strictly labeled and separated in prompts so the LLM sees exceptions/footnotes/referenced tables without ranking pollution.
- **Pass one evidence package per `(obligation, candidate_policy)` pair** (instead of squeezing 3 policies into `K=10`) to dramatically raise complete obligation coverage while staying within `~1.5–2.5k` tokens per call.
- Trigger global fallback **conditionally** (only on low Stage-1 similarity), not unconditionally at the expense of Stage-2 slots.
- Retain explicit `"unknown"` metadata and `warnings` (`scanned_tables_not_extracted`, `low_ocr_confidence_regions`), and do not treat retrieval scores as legal verdicts.
