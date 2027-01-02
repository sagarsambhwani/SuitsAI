# Phase 32A — Multi-Policy Catalogue & Impact Discovery Report

**Branch:** `recovery/32a-impact-discovery` (from `recovery/31d-reconstruction-service` @ `e236fc0`)  
**Scope:** SQLite local document catalogue over `services/reconstruction/` cached artifacts + 4 independent weight-free retrieval methods (`bm25`, `hierarchy`, `semantic` via local Ollama `nomic-embed-text:latest`, `hybrid_graph` with bounded 1-hop structural expansion) + lightweight HTML visual inspector.  
**Zero generative LLM calls. Zero Neo4j/vector DB. Zero holdout PDFs consumed (`41` untouched). Zero cloud/Phase 28 changes.**

---

## 1. Catalogue & Evaluation Setup

- **Catalogue DB (gitignored):** `data/phase32a/impact_catalogue.db` (SQLite, `documents`, `nodes`, `edges`, `embeddings`).
- **Corpus:** `19` already-exposed PDFs (`6` RBI regulations + `13` mixed bank policies, `1,747` substantive policy nodes embedded locally with `nomic-embed-text:latest`). Includes **same-institution clusters** (3 Nainital Bank policies, 2+ Union Bank policies, 2 Bank of Baroda policies, 1 DCB Bank policy), OCR'd scanned/hybrid policies (`scan_pure`, `scan_hybrid`, `b05_pol_comp`, `b06_pol_sdbr`, `b09_scan_hr`, `b10_scan_csr`), and unrelated distractors (`b09_scan_hr`, `b10_scan_csr`, `b06_pol_sdbr`).
- **Frozen judgments:** [JUDGMENTS.json](JUDGMENTS.json) (`4` regulations, `9` representative obligations, `12` policy relevance pairs / `8` primary, `49` target policy section links). **Explicitly provisional visual labels — NOT independently verified ground truth, NOT compliance gaps, and NOT legal applicability verdicts.**
- **Indexing & runtime:** `1,747` policy nodes embedded in `201.62 s` (cached in SQLite for reuse); `13` queries embedded in `2.75 s`; total wall time `218.82 s`; WS `172.5 MB`, **Peak RSS `178.8 MB`**.
- **Visual report (gitignored):** `F:/NewWorkspace/VoyagerAI-32a/data/phase32a/viewer/index.html` (side-by-side regulation left vs. ranked policies/sections right, expandable evidence, retrieval reasons, OCR warnings, zero CDN/server).

---

## 2. Comparative Scorecard (4 Methods, Exact Denominators)

Source: [results.json](results.json). All combinations use weight-free **Reciprocal Rank Fusion (`1 / (60 + rank)`)**.

| Method | Policy R@1 | Policy R@3 | **Primary R@3** | Policy R@5 | Policy P@5 | Section R@5 | Section R@10 | Multi-Policy @10 | Avg Latency |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **A. `bm25`** | `2/12` (`16.7%`) | `6/12` (`50.0%`) | `4/8` (`50.0%`) | `9/12` (`75.0%`) | `9/20` (`45.0%`) | `6/49` (`12.2%`) | **`11/49` (`22.4%`)** | **`3/9` (`33.3%`)** | `157.0 ms` |
| **B. `hierarchy`** | `1/12` (`8.3%`) | `4/12` (`33.3%`) | `3/8` (`37.5%`) | `9/12` (`75.0%`) | `9/20` (`45.0%`) | **`7/49` (`14.3%`)** | `7/49` (`14.3%`) | `2/9` (`22.2%`) | **`147.4 ms`** |
| **C. `semantic`** (`nomic-embed-text`) | **`3/12` (`25.0%`)** | **`7/12` (`58.3%`)** | **`7/8` (`87.5%`)** | `9/12` (`75.0%`) | `9/20` (`45.0%`) | `5/49` (`10.2%`) | `9/49` (`18.4%`) | **`3/9` (`33.3%`)** | `319.8 ms` |
| **D. `hybrid_graph`** | `2/12` (`16.7%`) | `6/12` (`50.0%`) | `5/8` (`62.5%`) | `9/12` (`75.0%`) | `9/20` (`45.0%`) | `4/49` (`8.2%`) | `10/49` (`20.4%`) | `2/9` (`22.2%`) | `324.0 ms` |

*Real bugs caught & fixed by unit tests before evaluation:* (1) `_cosine_scores` lacked `d_norm` for unnormalized vectors; (2) literal `"unknown"` title placeholders cross-matched `"unknown"` across unrelated docs in BM25; (3) bare section digits (`"1"`, `"2"`) removed from `_policy_heading_text` / `_node_hierarchy_text` so unrelated heading numbers never collide.

---

## 3. Representative Successes & Failures (Honest Assessment)

### Successes
1. **Primary policy discovery via `semantic` (`7/8 = 87.5%` @3):** Top-3 mean section cosine is **length-invariant**, so short `9p`–`18p` policies beat `54p`–`69p` distractors:
   - `pair3_rule` (Unauthorised EBTs): **`#1 bob_prot_2023*`, `#2 pair3_policy*`** (both banks!).
   - `pair1_rule` (Digital Payments TAT): **`#1 pair1_policy*`, `#2 scan_pure*`** (including pure scanned OCR policy!).
   - `pair2_rule` (Governance): **`#1 b08_pol_disc*`, `#2 pair2_policy*`** (both Union Bank versions!).
   - `b03_rbi_dpss` (Payment Systems): **`3/3` relevant policies in top 5** (`pair1_policy*`, `b07_pol_card*`, `scan_pure*`).
2. **Real cross-policy discovery beyond provisional labels:** On `pair3_rule:N065` (`76M`), retrieval also surfaced `scan_pure:N070/N071` (Compensation Policy fraud/liability clauses) and `pair1_policy:N047/N051/N052` (neighboring clauses inside the TAT section).
3. **Unknown metadata preserved cleanly:** `b08_pol_disc`, `bob_prot_2023`, `pair2_policy`, `b10_scan_csr`, `scan_hybrid` stayed `"unknown"` rather than guessing from filenames.

### Failures / Weaknesses Found
1. **`hybrid_graph` expansion displaced direct hits (`section_recall@5`: `7/49 → 4/49`):** Inserting 1-hop `[E]` neighbors *immediately after* each seed pushed direct matches (e.g., `pair3_policy:N024*`) out of the top 5 (`[scan_pure:N070, scan_pure:N061[E], scan_pure:N071, pair3_policy:N020, pair3_policy:N019[E]]`).
2. **Single-stage flat search lets long unrelated policies crowd top 5/10:** `bm25` and `hierarchy` repeatedly surfaced `scan_hybrid` (43p), `b07_pol_card` (54p), and `b08_pol_disc` (65p) on unrelated topics due to shared boilerplate tokens (`"bank"`, `"board"`, `"shall"`, `"policy"`).
3. **Greedy `RE_HEADER_ORG` header extraction in `catalogue.py`:** Captured non-org fragments like `"of the Credit Card policy of t"` (`b07_pol_card`), `"It has been the endeavour of B"` (`scan_pure`), and `"Banking Transactions THE NAINI"` (`pair3_policy`) instead of keeping `"unknown"`.
4. **Low section `Recall@10` (`14–22%`):** Caused by flat cross-policy search (no per-policy quota / two-stage scoping), adjacent clause granularity vs. exact node-ID labels, and duplicate policy versions (`pair2_policy` vs. `b08_pol_disc`) competing for top-10 slots.
5. **Same-institution metadata:** Several policies missed `institution` (`unknown`), and `b04_pol_rights` (Nainital Customer Rights) was missed in `@5` on `pair1_rule` by all 4 methods because its language is high-level principles rather than TAT/auto-reversal terminology.

---

## 4. Unit Tests

- `tests/test_impact_discovery.py` + `tests/test_reconstruction_service.py`: **`7 / 7` passed (`1.20 s`)** (metadata unknown/filename-ignored, embedding SQLite caching, all 4 methods, structural expansion edges, all 31D reconstruction checks).
- FastAPI/DB tests remain outside `VoyagerAI-phase24/.venv` (`fastapi`/`greenlet` absent).

---

## 5. Recommendations for Phase 32B

1. **Attach structural expansion as context, never inline:** Return `expanded_context` per direct hit instead of splicing `[E]` neighbors ahead of rank `#2–#5` direct matches (fixes `hybrid_graph` `section_recall@5` regression cleanly).
2. **Switch to two-stage discovery:** (Stage 1) Rank affected policies using `semantic` top-K section mean (`7/8 = 87.5%` primary R@3!) fused with IDF-weighted/boilerplate-filtered lexical signal; (Stage 2) Retrieve top-N clauses *within each selected policy* so long policies cannot crowd out concise ones.
3. **Tighten `RE_HEADER_ORG` fail-closed:** Restrict to clean capitalized legal-entity phrases on title/cover blocks only; leave noisy matches `"unknown"`.
4. **Group policy versions & institution scope:** Flag near-identical policy versions (`pair2_policy` 2025-26 vs. `b08_pol_disc` 2026-27) so both remain visible without cannibalizing top-K slots.
5. **Layer 3 → Layer 4 handoff:** Pass top-ranked candidate section pairs (plus `expanded_context` and `warnings`) into evidence-grounded LLM compliance reasoning only *after* fixing (1)–(3), keeping retrieval candidates strictly separated from compliance verdicts.
