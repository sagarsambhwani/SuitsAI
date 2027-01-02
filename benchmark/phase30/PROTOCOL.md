# Phase 30 — Real-World Baseline Evaluation Protocol

**Branch:** `recovery/30-real-world-baseline` (branched from `recovery/product-v1` @ `4a89427e74b6a02bbc8ef507987c55f99e0ef192`)  
**Engine under test:** Unchanged Phase 28 pipeline (`services/review/documents.py` → `benchmark/phase27d/document.py` → `benchmark/phase28/engine.py` → `benchmark/phase28/release.py`)  
**Status:** Locked **before** any inference run. Zero tuning, zero prompt changes, zero extraction edits, zero manual passage selection.

## Label Status Warning

> **PROVISIONAL LABELS — NOT HUMAN-VERIFIED LEGAL GROUND TRUTH.**  
> All 24 expected obligations in `benchmark/phase30/labels.json` were derived by reading both full public PDFs before running any inference. They serve as an honest baseline scorecard and must be reviewed by a human compliance/legal specialist before being treated as authoritative ground truth.

**Locked `labels.json` SHA-256:** `c14e97e275a2e502a4f119fbae82b97738667ac3c04831e47ae5ed8bb2775501`

## Selected Document Pair (1 Pair Baseline — Do Not Scale Yet)

Recovered from Phase 23 manifest (`b36f71b:benchmark/phase23/sources.json`, 60 public sources: 20 `rbi`, 30 `older`, 10 `later`).

| Role | Manifest ID | File | SHA-256 | Bytes | Pages | Doc Date | Effective / Basis |
|---|---|---|---|---:|---:|---|---|
| Regulation (`rule`) | `rbi/19846` | `198461dac1f0.pdf` | `3bad502ca7045e04fa0a875704f2a10680f1572b05954041da972dd6519e6b22` | 362,676 | 14 | 2026-06-24 | Effective for EBTs on/after 2027-01-01 |
| Older Bank Policy (`policy`) | `older/774a8` | `774a81f55479.pdf` | `545dc9d60fe162fbdf9781e8dc1fa61ae44e48b379bd4c068c7046e4c8b714a4` | 653,638 | 9 | June 2023 | Aligned to RBI/2017-18/15 (2017-07-06) |

- **Regulation URL:** https://rbidocs.rbi.org.in/rdocs/Notification/PDFs/NT16738E653AADCEC4217BEFFA92C050F69AD.PDF
- **Policy URL:** https://bankofbaroda.bank.in/-/media/Project/BOB/CountryWebsites/India/shareholders-corner2/2023/23-08/customer-protection-policy-2023-website-08-19.pdf
- **Applicability match:** Commercial Banks (excluding SFBs, Payments Banks, RRBs, LABs) — Bank of Baroda is a scheduled commercial bank.

## Pre-Run Structural Measurements (Unchanged `engine.plan()`)

- Rule ingestion (`pypdf`): 14 pages, 26,656 chars (21,523 non-whitespace), **70 extraction windows** (57 single-page, 13 two-page boundary windows).
- Policy ingestion (`pypdf`): 9 pages, 17,402 chars (13,961 non-whitespace), **48 extraction windows** (40 single-page, 8 two-page boundary windows).
- Comparison jobs generated: **57** single-page queries.
- Multi-page rule windows **skipped** by unchanged `engine.py` (`if len(window)!=1: continue`): **13** (`[1,2]` through `[13,14]`).
- Total LLM calls per full run: **175** (`rule: 70`, `policy: 48`, `compare: 57`).

## Provisional Obligation Mix (`labels.json`)

- **4** explicit numeric/term `gap` obligations (`OBL-01`..`OBL-04`)
- **15** missing/new-obligation `insufficient` obligations (`OBL-05`..`OBL-08`, `OBL-10`..`OBL-20`)
- **5** `aligned` obligations (`OBL-09`, `OBL-21`..`OBL-24`, three with nuance review notes)
- **3** obligations span page boundaries (`OBL-01` p.6–7, `OBL-03` p.7–8, `OBL-24` p.5–6)
- **2** policy-only tensions recorded separately (not in RBI 2026 Directions): notarized FIR/affidavit (> ₹25,000) and Force Majeure delayed-credit exemption.

## Metrics Recorded

1. Pages and content successfully ingested (`pypdf`, `unseen_by_page`, whitespace/spacing artifacts).
2. Obligations extracted and missed (extraction site match, invalid/empty/rejected windows, disagreements).
3. Relevant policy clauses retrieved (top-3 Jaccard shortlist recall per expected obligation).
4. Correct and incorrect gaps (proposed vs final guarded status).
5. Unsupported findings / false positives (including on `aligned` obligations).
6. Citation accuracy (verbatim match rate, missing/ambiguous quote flags).
7. Amendment / draft quality (on emitted `gap` findings).
8. Abstentions and `review` rate (`status='review'`, `insufficient`, `uncovered` extraction sites).
9. Processing time and resource consumption (wall clock, startup, per-call timing, RAM/GPU log stats).
10. First stage where each of the 24 expected obligations is lost:
    `ingestion` → `extraction` → `comparison_eligibility` → `retrieval` → `model_reasoning` → `citation_verification` → `numeric_or_actor_guard` → `retained`.

## Provider Comparison Plan

- **Local `LFM3`:** Run all 175 unchanged requests via `benchmark.phase26l.local.main` (`max_tokens=1024`, pinned weight SHA-256, Vulkan server, offline).
- **Groq `GPT-OSS 120B`:** Check `GROQ_API_KEY` availability safely without exposing values. If present, run on identical 175 requests (or exact matched subset if rate-limited). If absent, save the exact request batch under gitignored `data/phase30/` and document honestly as blocked on missing credential.
- **Gemini:** Same check for `GEMINI_API_KEY` on a small matched subset if quota permits; otherwise document honestly.

## Zero-Tuning Commitment

- Do NOT edit `services/review/*`, `benchmark/phase27*`, `benchmark/phase28/*`, prompts, schemas, or `labels.json` after this lock.
- Preserve every raw failure, invalid output, rejection, and timeout.
- Stop after reporting this ONE real document pair before scaling to the remaining Phase 23 dataset.
