# Phase 33B — Evidence-Grounded Compliance Reasoning Report

**Branch:** `recovery/33b-compliance-reasoning` (from `recovery/33a-intelligent-discovery` @ `f400277`)  
**Frozen expectations:** [EXPECTED_VERDICTS.json](EXPECTED_VERDICTS.json) (SHA-256 `966bb1ef…`, `20` pairs across **all `9` Phase 32A obligations**, frozen pre-inference). *Provisional visual labels — NOT human-verified legal ground truth; relevance labels (`JUDGMENTS.json`) kept strictly distinct from compliance verdict labels.*  
**No independent LLM evaluator yet (Phase 34). No second-pass loop. No retrieval optimization. Zero holdouts consumed (`41` untouched). Live Phase 28 untouched.**

---

## 1. Before / After Scorecard — Condition A (`D_llm_plan_rerank`) vs. Condition B (Oracle Diagnostic)

Source: [results.json](results.json). Wall time `1,072.27 s`.

| Model & Condition | Correct Verdicts | Missed Gaps | Unsupported Gaps | False Align | Approp. Abstain | Inc. Abstain | Clean Amendments | Critical Flags | Role Swaps | Invalid IDs |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **Gemini A** (full `20`, retrieved `33A D`) | **`12/20` (`60.0%`)** | **`0/3`** | `7/17` | `1/20` | `9/17` | **`0/3`** | **`10/10`** | **`0`** | **`0`** | **`0`** |
| **Gemini B** (full `20`, oracle diag.) | `11/20` (`55.0%`) | **`0/3`** | `6/17` | `3/20` | `8/17` | **`0/3`** | **`9/9`** | **`0`** | **`0`** | **`0`** |
| **Gemini A** (matched `8` subset) | **`6/8` (`75.0%`)** | **`0/3`** | — | — | — | — | — | **`0`** | **`0`** | **`0`** |
| **Gemini B** (matched `8` subset) | `5/8` (`62.5%`) | — | — | — | — | — | — | **`0`** | **`0`** | **`0`** |
| **Groq A** (matched `8`, retrieved `33A D`) | **`6/8` (`75.0%`)** | **`0/3`** | **`1/5`** | `1/8` | `3/5` | **`0/3`** | **`4/4`** | **`0`** | **`0`** | **`0`** |
| **Groq B** (matched `8`, oracle diag.) | `5/8` (`62.5%`) | `1/3` | `2/5` | **`0/8`** | `3/5` | `1/3` | **`4/4`** | **`0`** | **`0`** | **`0`** |

- **Provider cost / rate limits:**
  - **Gemini Flash Lite (`gemini-3.1-flash-lite`):** `77` reqs, `5` `429`s, `80,672` in / `44,637` out tok, `168.8 s` API time.
  - **Groq `openai/gpt-oss-120b`:** `64` reqs, **`36` `429`s**, `46,954` in / `22,645` out tok, `42.8 s` API time (heavy free-tier TPM throttling).
- **Grounding & deterministic verification (`56` total runs):** **`0` role swaps, `0` invalid IDs, `0` critical draft flags, `27/27` amendments passed all critical checks** (`3` non-critical `numeric_omission_in_draft` warnings on Gemini A and `3` on Gemini B; `0` flags on Groq).

---

## 2. Retrieval vs. Reasoning Failure Analysis

**Headline finding: Phase 33A `D_llm_plan_rerank` retrieval is NO LONGER the main bottleneck — *over-eager `gap` reasoning* is.**

- **Condition A tied or beat Condition B on both models** (Gemini `12/20` vs `11/20`; Groq `6/8` vs `5/8`), catching **`3/3` known gaps (`missed_gaps = 0/3`)** and cleanly abstaining on **`7/7` wrong-scope & ToC-heading traps (`p14–p20`)**.
- **The primary failure mode is *unsupported `gap` calls on incomplete/cross-policy/scanned evidence* (`7/17` Gemini A, `6/17` Gemini B):**
  - `p04`, `p06`: incomplete excerpts (`bob_prot_2023` negligence / dispute resolution) called `gap` instead of `insufficient` in both A and B.
  - `p08`, `p13`: pure scanned OCR PDF (`scan_pure`) carrying `scanned_tables_not_extracted` warning — Gemini still called `gap` instead of deferring for missing table extraction.
  - `p11`: general `Customer Rights Policy` (`b04_pol_rights`) penalized for not repeating `suo moto` mechanics (belongs in Compensation Policy).
  - `p09` (`pair1_rule:N036` vs `pair1_policy`): **subtle reasoning error** — equated *"Pro-active reversal"* (`P:pair1_policy:N050`, principal reversal) with *suo moto financial compensation* (`false_alignment`).
  - `p01` (`pair3_rule:N065` vs `pair3_policy`): right `gap` verdict and draft (`five calendar days from the date of occurrence`), but cited deferral clause `N051` rather than Table 2 (`N024`).

---

## 3. Representative Correct & Incorrect Findings

- **Correct (`p02`, `pair3_rule:N065` vs `bob_prot_2023`):** Caught `3 working days` vs `5 calendar days from date of occurrence` using `P:bob_prot_2023:N034` and drafted clean replacement wording preserving exact unit and trigger origin (`0` flags).
- **Correct abstentions (`p14–p20`, `7/7` Gemini):** Properly returned `insufficient` on Disclosure/Compensation policies lacking the three mandated control-function policies (`33C`/`33E`) and on the ToC-heading trap `b03_rbi_dpss:N011`.
- **Incorrect (`p09`, `false_alignment`):** Concluded `aligned` from `"Pro-active reversal"` without verifying that financial delay compensation itself is credited *suo moto*.
- **Incorrect (`p11`, `unsupported_gap`):** Asserted a `gap` against `b04_pol_rights` (general rights charter) for omitting payment-system `suo moto` mechanics.
- **Ambiguous diagnostic (`p13`, `scan_pure`):** Spotted a genuine wording issue in `P:scan_pure:N009` (`"date of receipt of complaint"` vs `T+5`), yet lacked the unextracted `4.B` table (`scanned_tables_not_extracted`) and did not hold for review.

---

## 4. Deliverables & Tests

- **Service code:** [services/reasoning/engine.py](../../services/reasoning/engine.py), [services/reasoning/viewer.py](../../services/reasoning/viewer.py), [services/reasoning/__init__.py](../../services/reasoning/__init__.py).
- **Tests:** `tests/test_reasoning_33b.py` + `33A/32B/32A/31D` suites — **`15 / 15` passed**.
- **Local visual inspector (gitignored):** `F:/NewWorkspace/VoyagerAI-33b/data/phase33b/viewer/index.html` (Obligation → Policy evidence → Structured comparison → Verdict & explanation → Proposed amendment → Verification flags, with Condition A/B & model switchers).

---

## 5. Recommendations for Phase 34 (Independent Evaluator & Second-Pass Adjudication)

1. **Add a cross-family independent evaluator (Groq `openai/gpt-oss-120b` reviewing Gemini Flash Lite's proposed `gap`/`aligned` findings only):** On the matched 8-pair slice, Groq A had only **`1/5` unsupported gaps** and **`0` flags**. Restricting Groq strictly to challenging non-`insufficient` findings cuts Groq calls sharply (reducing `36` free-tier `429`s!) while directly targeting Gemini's **`7/17` unsupported gaps**.
2. **Enforce deterministic "hold for review" on `scanned_tables_not_extracted`:** Currently `verify_finding` only warns on `aligned` for scanned tables — extend it to also flag `gap` when comparing table-dependent obligations (`Table 1`, `TAT`) against scanned PDFs.
3. **Add one bounded second-pass adjudication step** (`supported` / `uncertain` / `rejected`) only when the evaluator disagrees with the reasoner, preserving genuinely unresolved cases as `insufficient`/human-review.
4. **Keep `p01`–`p20` labeled provisional** and run a blind end-to-end adjudication on a subset of the **`41` untouched holdouts** only after Phase 34 evaluator + second-pass locks down unsupported gaps.
