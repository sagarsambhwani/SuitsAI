# Phase 30 — Real-World Baseline Evaluation Report

**Branch:** `recovery/30-real-world-baseline` (from integrated `recovery/product-v1` @ `4a89427e74b6a02bbc8ef507987c55f99e0ef192`)  
**Scope:** ONE genuine real-world RBI regulation vs. older commercial bank policy (unchanged Phase 28 engine, zero tuning, zero prompt changes, zero manual passage selection).  
**Status:** Complete for local `LFM3`. Hosted comparisons (`Groq GPT-OSS 120B`, `Gemini`) **blocked on missing API keys** (see Provider Comparison). **Do not scale yet until reviewed.**

> **Provisional Labels Notice:** All 24 expected obligations in [labels.json](labels.json) (locked SHA-256 `c14e97e275a2e502a4f119fbae82b97738667ac3c04831e47ae5ed8bb2775501`, written **before** any inference) are **provisional analyst-derived labels, NOT human-verified legal ground truth**.

---

## Executive Summary

**The unchanged Phase 28 pipeline with local `LFM3` produced `0 / 49` verified findings (`100.0%` routed to `review`, `24 / 24` rule extraction sites `uncovered`) on a real 14-page RBI regulation vs. 9-page bank policy.**

The system did **not** fail because pages were unreadable — `pypdf` and sliding windows covered **100%** of non-whitespace characters on all 23 pages, and simple Jaccard top-3 retrieval hit the right policy page on **14 / 15** applicable obligations (`93.3%`). Instead, the pipeline collapsed in **three stacked failure modes** after ingestion:

1. **Strict extraction citation filtering dropped 88.7% of rule candidates (`212 → 24`) and 86.7% of policy candidates (`128 → 17`).** Only **2 / 24** provisional obligations (`OBL-15`, `OBL-18`) survived into accepted rule extraction sites; pages 3, 5, 11, and 12 produced **0** accepted sites.
2. **Compare generation truncated at `max_tokens=1024` on `34 / 57` calls (`59.6%`), including `4 / 4` calls on page 6 (100%) and `3 / 4` on pages 3, 7, 8, and 10.** Compare consumed **73.1%** of total wall time (`1,239.6s` of `1,695.5s`).
3. **Local `LFM3` failed on reasoning fidelity on the `23` calls that did finish (`stop`).** It proposed `gap` on **`41 / 49` (`83.7%`)** emitted items (including the page-1 circular header and page-14 signature block), **frequently swapped rule and policy text**, **mangled Indian Rupee `₹` to Nigerian Naira `₦`** on `OBL-04` (`76T(1)`), and on the single best catch (`OBL-02` `76Q`: 45/60 days vs. 90 days) **wrote a contradictory draft** that kept *"Overall complaint resolution timeline is 90 days from receipt."*

The Phase 28 safety guards (`verify()` + `release.guarded()`) **worked as designed** by holding all 49 noisy/broken findings in `review` instead of emitting false legal advice — proving the guardrails protect users, while proving the unchanged extraction + reasoning stack is not yet reliable on full-length real banking PDFs.

---

## Document Pair Tested (Manifest `b36f71b`)

| Role | ID | File | SHA-256 | Pages | Chars (non-ws) | Date |
|---|---|---|---|---:|---:|---|
| Rule (`rbi`) | `19846` | `198461dac1f0.pdf` | `3bad502ca704…` | 14 | 26,656 (21,523) | 2026-06-24 (effective 2027-01-01) |
| Policy (`older`) | `774a8` | `774a81f55479.pdf` | `545dc9d60fe1…` | 9 | 17,402 (13,961) | June 2023 (RBI 2017 basis) |

- Rule: *RBI (Commercial Banks - Responsible Business Conduct) Third Amendment Directions, 2026* (`NT16738E653AADCEC4217BEFFA92C050F69AD.PDF`).
- Policy: *Bank of Baroda — Customer Protection Policy (Unauthorized Electronic Banking Transactions)* (`customer-protection-policy-2023-website-08-19.pdf`).
- Full details and URLs: [PROTOCOL.md](PROTOCOL.md).

---

## Metrics Scorecard (Local `LFM3`, Unchanged Engine)

| Dimension | Measured Value | Notes |
|---|---|---|
| **Ingestion coverage** | Rule `14/14` pages (`0` unseen non-ws), Policy `9/9` (`0` unseen non-ws) | `pypdf` spacing artifacts in rule: `8` hyphen-space splits + `9` mid-word splits (`EBT s`, `t he`, `M echanisms`, `c omplaints`, `f raudulent`, `D irections`). Policy: `1` hyphen split, `0` mid-word suspects. |
| **Extraction — Rule** | `70` windows (`0` invalid, `0` empty), `212` raw → **`24` accepted (`11.3%`)**, `188` rejected, `5` disagreements | Top cite failures: `actor` `166`, `action` `91`, `condition` `30`, `deadline` `16`, `exception` `11`. Zero accepted sites on pages 3, 5, 11, 12. |
| **Extraction — Policy** | `48` windows (`0` invalid, `0` empty), `128` raw → **`17` accepted (`13.3%`)**, `111` rejected, `0` disagreements | Top cite failures: `actor` `87`, `action` `58`. Zero accepted sites on pages 1 and 9 (Table-3/Table-4 channels). |
| **Obligation extraction recall** | **`2 / 24`** provisional obligations matched an accepted rule site (`OBL-15`, `OBL-18`) | Accepted rule sites also included fragments/table headers (`'review'`, `'To customer – ₹15,000'`, `'Please refer to'`). |
| **Comparison eligibility** | `57` single-page compare queries run; **`13` two-page boundary windows skipped** | `if len(window)!=1: continue` skipped `[1,2]`..`[13,14]`. Full sentences for `OBL-01`, `OBL-03`, `OBL-24` span page breaks (though operative anchor phrases appeared in adjacent single-page windows). |
| **Policy retrieval (top-3 Jaccard)** | **`14 / 15` (`93.3%`)** applicable obligations retrieved an expected policy page | Only miss: `OBL-17` (`76S`, expected p.3; shortlisted p.4, p.5). |
| **Compare completion** | `23 / 57` `stop` (`40.4%`), **`34 / 57` `length` truncated (`59.6%`)** | Truncated pages: p.6 (`4/4`), p.3 (`3/4`), p.7 (`3/4`), p.8 (`3/4`), p.10 (`3/4`), p.12 (`4/5`). |
| **Correct / incorrect gaps** | **Verified:** `0` emitted gaps. **Raw proposed:** `41 gap`, `7 aligned`, `1 insufficient` | Only `OBL-02` (`76Q`) correctly contrasted `45`/`60` vs. `90` days in raw prose. Raw `gap` also flagged p.1 circular header, p.14 signature block, and rule-vs-rule text. |
| **Unsupported findings / FP** | **Verified:** `0` (all held in `review`). **Raw:** widespread role-swaps & false gaps | Example: `p.1` `[01]–[04]` copied bank policy text into `rule_quote`; `p.11` compared rule `76U` against rule `76V` and rule `76V` against rule `85`. |
| **Citation accuracy (49 emitted)** | Rule quotes valid: **`16 / 49` (`32.7%`)**; Policy quotes valid: **`10 / 49` (`20.4%`)** | Policy failures: `30/39` were **near-verbatim (≥80% token overlap)** failing strict match, `8` <80%, `1` ambiguous. Rule failures: `22/33` were **<80% overlap** (role swap/paraphrase), `7` ≥80%, `4` ambiguous. |
| **Amendment / draft quality** | **Verified:** `0` drafts released. **Raw:** defective | `OBL-02` draft contradicted itself (retained *"90 days"*); `OBL-04` mangled `₹` → `₦` (`₦50,000`, `₦25,000`); header/signature drafts fabricated clauses. |
| **Abstentions & `review` rate** | **`49 / 49` (`100.0%`) `status='review'`**; `24 / 24` rule sites `uncovered` | Unguarded `engine.evaluate()` and guarded `release.guarded()` produced identical `49/49` `review` because every finding already had citation/linking flags. |
| **Time & resources** | Total **`1,695.5s` (`28m 15s`)**; `plan 1.4s`, `inference 1,693.6s`, `eval 0.4s` | `74,313` prompt + `72,868` generated tokens (`54.93 tok/s` Vulkan1). `llama-server` peak WS **`1,644.9 MB`** (WS `817.8 MB` snapshot at 126/175); Python peak `107.5 MB`. |

### Latency & Truncation by Stage

| Stage | Calls | Total Time | Avg Time | Avg In / Out Tokens | Truncated (`length`) |
|---|---:|---:|---:|---:|---:|
| `rule` extract | 70 | 238.1s | 3.40s | 245.9 / 198.5 | 0 |
| `policy` extract | 48 | 176.8s | 3.68s | 228.0 / 172.2 | 0 |
| `compare` | 57 | 1,239.6s | 21.75s | 809.8 / 889.5 | **34 (59.6%)** |

### Top Verification Flags (49 Emitted Findings; Multiple Flags per Finding)

| Flag | Count |
|---|---:|
| `policy action missing or ambiguous` | 47 |
| `rule action missing or ambiguous` | 45 |
| `policy quote missing or ambiguous` | 39 |
| `rule quote missing or ambiguous` | 33 |
| `Missing draft` | 3 |
| `policy context outside quote` | 1 |
| `rule context outside quote` | 1 |
| `rule has competing readings` | 1 |

---

## Key Numeric Gap Deep Dive (`OBL-01`..`OBL-04`)

1. **`OBL-01` (`76M`, third-party breach: 5 calendar days vs. 3 working days)** — Sentence spans p.6–7 (multi-page window `[6,7]` skipped). Single-page p.7 window (`4e6f20a8`) **truncated (`length`)**. Never extracted.
2. **`OBL-02` (`76Q`, complaint resolution: 45/60 calendar days vs. 90 days)** — Closest success. Window `a4bd68ec` finished (`stop`) and identified 45/60 vs. 90 days, **but** spliced `policy_quote` with `...` and typo `transa notified`, dropped hyphen in `cross border`, failed action link (`76Q` unextracted), hallucinated *"a separate 90-day resolution period"* in the rule, and **wrote a contradictory draft** retaining `"Overall complaint resolution timeline is 90 days from receipt"`.
3. **`OBL-03` (`76R`, shadow reversal: 5 calendar days credit card vs. 8/85 working days)** — Sentence spans p.7–8 (multi-page window `[7,8]` skipped). Single-page p.7 window (`2b48e607`) **truncated (`length`)**; `a4bd68ec` mentioned 8/85 working days only as side context inside `76Q`. Never extracted.
4. **`OBL-04` (`76N / 76T(1)`, customer-negligence small-value compensation: 85% / ₹25k vs. 100% liability)** — Window `34cbebbc` finished (`stop`), **mangled `₹` to `₦` (`₦50,000`, `₦25,000`)**, put the rule's own `Explanation:` sentence inside `policy_quote`, and failed citation/action linking.

---

## First Loss Stage per Provisional Obligation (All 24)

In unchanged `engine.py`, **extraction** (used for `verify()` action linking) and **compare** (run on raw single-page windows) operate as parallel paths that converge at `verify()`. Both columns are shown honestly:

| ID | Clause (Page) | Exp. | Spans | Extraction Path First Loss | Compare Path First Loss | Policy Page Hit | Any `stop` |
|---|---|---|---|---|---|---|---|
| `OBL-01` | `76M` (p.6–7) | `gap` | Yes | `extraction_cite_filter` | `compare_truncation` | True (`[3,4]`) | False |
| `OBL-02` | `76Q` (p.7) | `gap` | No | `extraction_cite_filter` | `citation_verification` | True (`[3,5]`) | True |
| `OBL-03` | `76R` (p.7–8) | `gap` | Yes | `extraction_cite_filter` | `model_reasoning` | True (`[3,4,5]`) | True |
| `OBL-04` | `76N, 76T(1)` (p.7–8) | `gap` | No | `extraction_cite_filter` | `model_reasoning` | True (`[3,4,5]`) | True |
| `OBL-05` | `76T(5)` (p.10) | `insufficient` | No | `extraction_cite_filter` | `compare_truncation` | N/A | False |
| `OBL-06` | `76D` (p.5) | `insufficient` | No | `extraction_cite_filter` | `model_reasoning` | True (`[2,4,5,6,7]`) | True |
| `OBL-07` | `76E` (p.5) | `insufficient` | No | `extraction_cite_filter` | `compare_truncation` | True (`[4,5,6]`) | False |
| `OBL-08` | `85` (p.11) | `insufficient` | No | `extraction_cite_filter` | `model_reasoning` | N/A | True |
| `OBL-09` | `76C` core (p.5) | `aligned` | No | `extraction_cite_filter` | `model_reasoning` | True (`[2,6,7]`) | True |
| `OBL-10` | `76C` verify (p.5) | `insufficient` | No | `extraction_cite_filter` | `model_reasoning` | True (`[2,4,5,6,7]`) | True |
| `OBL-11` | `76G, 76J` (p.5–6) | `insufficient` | No | `extraction_cite_filter` | `model_reasoning` | N/A | True |
| `OBL-12` | `76G(2)` (p.6) | `insufficient` | No | `extraction_cite_filter` | `compare_truncation` | True (`[3,6,9]`) | False |
| `OBL-13` | `76G(3)` (p.6) | `insufficient` | No | `extraction_cite_filter` | `compare_truncation` | True (`[3,6,9]`) | False |
| `OBL-14` | `76H` (p.6) | `insufficient` | No | `extraction_cite_filter` | `compare_truncation` | N/A | False |
| `OBL-15` | `76I` (p.6) | `insufficient` | No | `retained_in_extraction` (`[6]`) | `compare_truncation` | N/A | False |
| `OBL-16` | `76K` (p.6) | `insufficient` | No | `extraction_cite_filter` | `compare_truncation` | N/A | False |
| `OBL-17` | `76S` (p.8) | `insufficient` | No | `extraction_cite_filter` | `retrieval` | False (`[4,5]`) | False |
| `OBL-18` | `76T(6)-(7)` (p.10) | `insufficient` | No | `retained_in_extraction` (`[15,19]`) | `compare_truncation` | N/A | False |
| `OBL-19` | `76U` (p.11) | `insufficient` | No | `extraction_cite_filter` | `model_reasoning` | N/A | True |
| `OBL-20` | `76V` (p.11) | `insufficient` | No | `extraction_cite_filter` | `model_reasoning` | N/A | True |
| `OBL-21` | `76L` (p.6) | `aligned` | No | `extraction_cite_filter` | `compare_truncation` | True (`[3,4,5]`) | False |
| `OBL-22` | `76O` (p.7) | `aligned` | No | `extraction_cite_filter` | `compare_truncation` | True (`[3,4,5]`) | False |
| `OBL-23` | `76J` (p.6) | `aligned` | No | `extraction_cite_filter` | `compare_truncation` | True (`[3,4,5,6]`) | False |
| `OBL-24` | `76G(1)` (p.5–6) | `aligned` | Yes | `extraction_cite_filter` | `compare_truncation` | True (`[3,6,9]`) | False |

*Counts:* Extraction path: **`22` lost at `extraction_cite_filter`, `2` retained**. Compare path: **`13` lost at `compare_truncation`, `9` at `model_reasoning`, `1` at `citation_verification` (`OBL-02`), `1` at `retrieval` (`OBL-17`)**. Note `OBL-01`, `OBL-03`, and `OBL-24` also lost their cross-page boundary windows (`skipMW=1`).

---

## Provider Comparison (Matched Inputs)

| Provider | Status | Reason |
|---|---|---|
| Local `LFM3` (Vulkan1) | **Completed** (`175/175`) | Full baseline captured above; raw responses saved in gitignored `data/phase30/30-local.jsonl`. |
| Groq `GPT-OSS 120B` | **Blocked (missing credential)** | `GROQ_API_KEY` is not set in Process, User, or Machine environment, and no `.env` file contains it. |
| Gemini | **Blocked (missing credential)** | `GEMINI_API_KEY` / `GOOGLE_API_KEY` are not set in Process, User, or Machine environment, and no `.env` file contains them. |

The **exact 175-request payload** (`batch.jsonl` + `plan_meta.json`) is preserved locally under gitignored `data/phase30/` so Groq `GPT-OSS 120B` and a matched Gemini subset can be run on identical inputs without re-planning once keys are supplied.

---

## Measured Priorities (Do NOT Scale Yet)

Do not scale to the other 59 Phase 23 documents or tune against this single pair until the owner reviews these findings. Strictly based on measured Phase 30 evidence, the highest-leverage next fixes are:

1. **Test a stronger model (`Groq GPT-OSS 120B` / `Gemini`) on the saved `data/phase30/batch.jsonl` first** — separates model limits (`59.6%` truncation, role swaps, `₹` → `₦`, contradictory draft) from pipeline limits with zero code churn.
2. **Eliminate `compare` truncation (`max_tokens=1024` lost `34/57` calls, `100%` of page 6)** and decouple non-duty pages (headers, signatures, Annex forms) from gap emission.
3. **Fix extraction `cite()` brittleness (`88.7%` rule / `86.7%` policy rejection) and `pypdf` mid-word/hyphen normalization** (`EBT s`, `t he`, `M echanisms`, `third- party`) while preserving strict grounding checks (not silently weakening verification).
4. **Address multi-page boundary windows (`13` skipped)** once extraction and single-page comparison stop collapsing.

## Reproduction Files

- Protocol: [PROTOCOL.md](PROTOCOL.md)
- Provisional locked labels: [labels.json](labels.json)
- Machine-readable results: [results.json](results.json)
- Scripts (engine unchanged): [run.py](run.py), [analyze.py](analyze.py), [forensic.py](forensic.py)
- Raw local artifacts (gitignored): `data/phase30/{batch.jsonl,plan_meta.json,30-local.jsonl,30-local.log,review.json,review_unguarded.json,timing.json,analysis.json}`
