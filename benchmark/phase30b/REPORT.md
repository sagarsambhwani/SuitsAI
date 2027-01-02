# Phase 30B — Model Capability Isolation Report (Updated with Hosted Runs & 16k Window)

**Branch:** `recovery/30b-model-comparison` (from `recovery/30-real-world-baseline` @ `14b341ea7c3229d05759764adbed410d061c1355`)  
**Phase 30 preserved unchanged?** Yes (`benchmark/phase30/*` untouched).  
**Production engine modified?** **No** (`services/`, `benchmark/phase27*`, `benchmark/phase28/*`, `apps/*`, `recovery/product-v1`, `main` untouched).  
**Subset lock:** [subset.json](subset.json) (27 frozen jobs from `data/phase30/batch.jsonl`, SHA-256 `0cdb794a6908e957c50ccc843fbe95830e174c82e3d0744c6c5186333b0c5c44`).

> **Provisional labels notice:** Scoring reuses locked Phase 30 provisional labels ([labels.json](../phase30/labels.json), SHA-256 `c14e97e2…`), which are **analyst-derived provisional labels, NOT human-verified legal ground truth**.  
> **Credentials:** Hosted keys were loaded strictly from gitignored `data/phase30b/.env.hosted` — never logged, printed, or committed. Owner reminded to rotate any keys shared in chat.

---

## Executive Summary

Testing **local `LFM3` (`1024`, `2048`, `16k`)**, **Groq `openai/gpt-oss-120b`**, **`gemini-3.1-flash-lite`**, and **`gemini-4-hydrogen` (partial)** on the exact same frozen 27-job subset isolates **both** failure sources cleanly:

1. **Semantic reasoning, role swaps, truncation, and abstention are primarily a MODEL gap (`LFM3` vs. hosted models).** Moving from local `LFM3` to `Gemini 3.1 Flash Lite` or `Groq GPT-OSS 120B`:
   - Cut role swaps (`R ↔ P`) from **`61.5% → 0.0%`**,
   - Cut compare truncation from **`33.3% → 0.0%`**,
   - Restored proper `insufficient` abstentions from **`0 → 11/25` (Groq) / `18/30` (Gemini 3.1 Flash Lite)**,
   - Cut non-obligation false `gap`s from **`5 → 1` (Groq) / `0` (Gemini 3.1 Flash Lite)**,
   - Cut compare latency by **12–17×** (`19.2 s/call → 1.12–1.55 s/call`),
   - **AND** even with a **`16k` context window / `4096` output budget**, local `LFM3` still emitted **`26/28` `gap`, `0` `insufficient`, `35.7%` role swaps, and only `10.7%` valid policy quotes** on the 4 previously-truncated calls.
2. **Extraction collapse is a PIPELINE design bug across *every* model.** Even frontier `openai/gpt-oss-120b` got only **`1/25` (`4.0%`) rule** and **`0/9` (`0.0%`) policy** accepted — **worse than LFM3**! All four models got **`0` accepted cross-page extractions**. Across all 299 Phase 30 rejections, only **`7/299` (`2.3%`)** were genuine hallucinations; **`146/299` (`48.8%`)** were `ambiguous_match` (repeated `"bank"`/`"customer"` in a window) and **`40/299` (`13.4%`)** were `formatting_difference` (`pypdf`/slash/hyphen spacing).
3. **Deterministic verification remains non-negotiable even for frontier models.** On `OBL-04` (`34cbebbc`), **Groq `GPT-OSS 120B` hallucinated `₹250,000` instead of `₹25,000` (`10×` error!)** inside its amendment draft. On `OBL-03` (`2b48e607`), **`Gemini 3.1 Flash Lite`** marked credit-card shadow reversal `aligned` against policy's `8 working days` because the `5 calendar days` clause fell on page 8 (cross-page split).

---

## 1. Full Comparative Scorecard (Locked 27-Job Matched Subset)

Source: [results_all.json](results_all.json) (and earlier [results.json](results.json)).

| Metric | LFM3 `1024` (P30) | LFM3 `2048` (cmp) | LFM3 `16k`/4096 (4 calls) | Groq `openai/gpt-oss-120b` | `gemini-3.1-flash-lite` | `gemini-4-hydrogen` (5 ext only) |
|---|---:|---:|---:|---:|---:|---:|
| **Status** | Completed (27/27) | Completed (12/12) | Completed (4/4) | Completed (27/27) | Completed (27/27) | Partial (5/27; cancelled, 84s/call) |
| **Rule extract accept** | `6/39` (`15.4%`) | same | — | **`1/25` (`4.0%`)** | `6/32` (`18.8%`) | **`8/15` (`53.3%`)** |
| **Policy extract accept** | `1/9` (`11.1%`) | same | — | **`0/9` (`0.0%`)** | `1/3` (`33.3%`) | — |
| **Cross-page extract (3w)** | `0/12` | same | — | **`0/9`** | **`0/12`** | — |
| **Non-obl extract empty (3w)** | `0/3` | same | — | **`3/3`** | `2/3` | — |
| **Actor-fail / action-OK** | `23/33` | — | — | `12/33` | `15/28` | **`6/7`** |
| **Compare `stop` / `length`** | `8/12` / `4` (`33.3%`) | `9/12` / `3` (`25.0%`) | `4/4` / `0` (`0%`) | **`12/12` / `0`** | **`12/12` / `0`** | — |
| **Findings (`gap`/`aligned`/`insuff`)** | `12 / 1 / 0` (`13`) | `16 / 2 / 0` (`18`) | `26 / 2 / 0` (`28`) | `9 / 5 / 11` (`25`) | `5 / 7 / 18` (`30`) | — |
| **Rule quote valid (`cite()`)** | `5/13` (`38.5%`) | `6/18` (`33.3%`) | `8/28` (`28.6%`) | `11/25` (`44.0%`) | **`27/30` (`90.0%`)** | — |
| **Policy quote valid (`cite()`)** | `2/13` (`15.4%`) | `2/18` (`11.1%`) | `3/28` (`10.7%`) | `11/25` (`44.0%`) | **`28/30` (`93.3%`)** | — |
| **Role swaps (`R ↔ P`)** | **`8/13` (`61.5%`)** | **`11/18` (`61.1%`)** | **`10/28` (`35.7%`)** | **`0/25` (`0.0%`)** | **`0/30` (`0.0%`)** | — |
| **Non-obl false `gap`s (`p.1/13/14`)** | `5` | `5` | — | `1` (p.1 title) | **`0`** | — |
| **`₹ → ₦` corruption** | `1` (`34cbebbc`) | `1` (`34cbebbc`) | `0` | `0` | `0` | — |
| **Compare tokens (in / out / rs)** | `10,170 / 9,082 / 0` | `10,170 / 12,505 / 0` | `4,015 / 7,810 / 0` | `13,886 / 7,419 / 2,374` | `11,969 / 5,337 / 1,314` | — |
| **Compare time (sum / avg)** | `230.0s / 19.17s` | `207.0s / 17.25s` | `126.1s / 31.51s` | **`13.5s / 1.12s`** | **`18.6s / 1.55s`** | *(ext: 28–119s/call)* |
| **Rate limits (`429` retries)** | N/A | N/A | N/A | `5` (all recovered; `8,000` TPM, `100` RPD/req cap) | **`0`** | `0` |

*Notes:*
- `OpenRouter` key probed `200` (`is_free_tier: True`) but was not needed once Groq and Gemini completed the full 27-job subset.
- `gemini-2.5-flash` and `gemini-2.5-flash-lite` returned `404` (deprecated on this API key); `gemini-4-hydrogen` succeeded `200` on 5/5 calls with `500–995` reasoning tokens and `28.4–119.4s` latency (avg `83.9s`), so it was cancelled after 5 calls in favor of `gemini-3.1-flash-lite` (`0.74–1.99s/call`).
- **Groq & Gemini token window:** Both ran with `max_completion_tokens` / `maxOutputTokens = 4096` (zero truncations; Groq free-tier TPM cap is `8,000`, so `16,384` would cause immediate `429` TPM blocks without adding value since max actual output was `1,002` tokens). Local `LFM3` explicitly tested **`-c 16384`** with `max_tokens=4096`.

---

## 2. Key Numeric Conflicts & Amendment Quality Check

| Window (Provisional Obl.) | LFM3 `1024` / `2048` / `16k` | Groq `openai/gpt-oss-120b` | `gemini-3.1-flash-lite` |
|---|---|---|---|
| `4e6f20a8` (p.7 `OBL-01` `76M`, 5 cal vs 3 work) | Truncated at `1024` & `2048`; stopped at `2,104` tok in `16k` with **9 noisy `gap`s**, `0/9` policy quotes valid | `gap` `5 cal` vs *"as soon as aware"* (missed Table-2 p.8 `3 work` — not in shortlist); `rQ=OK, pQ=XX` | `gap` `5 cal` vs *"as soon as aware"* (clean draft; missed Table-2 p.8 — not in shortlist); **`rQ=OK, pQ=OK`** |
| `a4bd68ec` (p.7 `OBL-02` `76Q`, 45/60 cal vs 90 days) | Spotted `45/60` vs `90`, **contradictory draft kept *"90 days"***, `rQ=XX, pQ=XX` | **Caught BOTH `45` and `60` vs `90` days + value-dating + `insufficient` for `76T`**, clean drafts; `2/4 rQ`, `3/4 pQ` | **Caught `45` domestic & `60` cross-border vs `90` days**, clean draft, `3/4 rQ/pQ` |
| `2b48e607` (p.7 `OBL-03` `76R`, 5 cal credit card vs 8/85 work) | Truncated at `1024`; `stop` at `1,375` tok (`2048`/`16k`) with `[0],[1]` real + **`[2],[3],[4]` policy-self swaps**, `0/5 pQ` | Caught value-dating/no-interest `gap` (also noted unconditional reversal); `rQ=OK, pQ=XX` | `insufficient` for value-dating (clean draft), **BUT marked credit-card shadow reversal `aligned`** — missed `5 cal days` on **p.8** (cross-page split!); `2/2 rQ/pQ` |
| `34cbebbc` (p.8 `OBL-04` `76T(1)`, 85% / ₹25k vs 100%) | **Mangled `₹` → `₦`**, role-swapped `Explanation:` into `policy_quote`, `rQ=XX, pQ=XX` | Caught `gap`, **BUT draft wrote `₹250,000` instead of `₹25,000` (`10×` error!)**; `rQ=XX, pQ=OK` | **Caught BOTH NCRP/1930 + 5 cal days AND `85%` / `₹25,000` once per lifetime**, exact clean drafts; **`2/2 rQ/pQ`** |

---

## 3. Classification of All 299 Saved Phase 30 Extraction Rejections

Source: [rejection_classification.json](rejection_classification.json) (all `340` raw Phase 30 `LFM3` items across `70` rule + `48` policy windows: `41` accepted, **`299` rejected**).

| Primary Item Bucket (Mutually Exclusive) | Rule (`188`) | Policy (`111`) | Combined (`299`) | % of Rejections |
|---|---:|---:|---:|---:|
| **`ambiguous_match`** (duplicate substring in window) | 81 | 65 | **146** | **48.8%** |
| **`paraphrase`** (non-contiguous splice / rewording) | 54 | 29 | **83** | **27.8%** |
| **`formatting_difference`** (space/slash/hyphen/`pypdf` split) | 32 | 8 | **40** | **13.4%** |
| **`incorrect_actor_or_action_identification`** (word-clip / wrong window) | 17 | 6 | **23** | **7.7%** |
| **`genuine_hallucination`** (<45% content-token overlap) | 4 | 3 | **7** | **2.3%** |

- **`143 / 299` (`47.8%`)** had a valid `action` rejected solely because `actor` failed `cite()` (`117` on `actor` alone).
- Confirmed identical pattern on **hosted models**: Groq rejected `33/34` items (`12` `ambiguous_match`, `17` `paraphrase`, `2` `formatting_difference`, `1` `word_boundary_clip`, `1` `genuine_hallucination`); Gemini 3.1 Flash Lite rejected `28/35` (`15` `ambiguous_match`, `9` `paraphrase`, `2` `formatting_difference`, `2` `genuine_hallucination`); Gemini 4 Hydrogen rejected `7/15` (`6/7` had valid `action`, `5` `actor:ambiguous_match`).
- *Honest nuance:* `ambiguous_match` contains both valid repeated actors (`"bank"`, `"customer"`, `"Reserve Bank"`) and some weak role choices (`"EBT"`, `"Customer Protection Policy"`).

---

## 4. Span-ID Evidence Selection Assessment (Analysis Only)

| Failure Mode (Measured) | Eliminated by Disjoint Span IDs (`R-*` / `P-*`)? | Notes |
|---|---|---|
| Extraction `formatting_difference` (`40/299` LFM3; `2` Groq; `2` Gemini) | **Yes (100%)** | Code slices exact unmodified text from span ID. |
| Extraction `ambiguous_match` (`146/299` LFM3; `12` Groq; `15` Gemini) | **Yes for uniqueness** | Resolves duplicate `"bank"`/`"customer"` deterministically; still needs role filtering. |
| Extraction `paraphrase` / splice (`83/299` LFM3; `17` Groq; `9` Gemini) | **Yes for reproduction** | Model picks discrete span IDs instead of rewording. |
| `word_boundary_clip` (`19` LFM3 field hits) | **Yes — if sentence/clause-aligned** | Requires replacing fixed char-offset sliding windows. |
| Compare quote misses (`56%` Groq, `7–10%` Gemini, `62–85%` LFM3) | **Yes (100%)** | Eliminates verbatim reproduction & `...` splice errors completely. |
| Cross-doc role swaps (`61.5%` LFM3; `0%` Groq/Gemini) | **Structurally prevented** | Disjoint namespaces (`R-*` vs `P-*`) reject swaps at schema level. |
| **Groq `₹250,000` vs `₹25,000` draft error / `OBL-02` *"90 days"* draft** | **NO** | Free-text drafts still require deterministic numeric/bounds/symbol guards. |
| **Cross-page split (`OBL-03` p.7–8) & shortlist miss (`OBL-01` Table-2 p.8)** | **NO (orthogonal)** | Requires cross-page clause grouping and better retrieval (not just Jaccard top-3). |

---

## 5. Recommended Fix Priority (Evidence-Backed)

1. **Adopt disjoint, sentence/clause-aligned source span IDs (`R-*` / `P-*`) for extraction & compare** — immediately fixes the #1 cross-model pipeline killer (`ambiguous_match` + `paraphrase` + `formatting_difference` + `word_boundary_clip`, where even `gpt-oss-120b` scored `4%` / `0%` extraction!).
2. **Use `gemini-3.1-flash-lite` or `openai/gpt-oss-120b` (not local `LFM3`) as the default reasoning backend for real-world PDFs** — `0%` role swaps, `0%` truncation, `1.1–1.6s/call`, proper `insufficient` abstentions. *(Keep local `LFM3` optional for offline/private mode, with explicit disclaimer.)*
3. **Add cross-page clause grouping + better retrieval for annex tables** — fixes both measured misses of the hosted models (`OBL-03` `5 cal days` split p.7→p.8; `OBL-01` Table-2 `3 working days` on p.8 missing from shortlist).
4. **Keep & strengthen deterministic draft numeric/currency verification** — catches real frontier errors like Groq's `₹250,000` (vs `₹25,000`), LFM3's `₹ → ₦`, and LFM3's contradictory *"90 days"* draft.

---

## 6. Files Committed (`benchmark/phase30b/`)

- [PROTOCOL.md](PROTOCOL.md), [subset.json](subset.json) (SHA-256 `0cdb794a…`)
- [rejection_classification.json](rejection_classification.json), [results.json](results.json) (1024 vs 2048), [results_all.json](results_all.json) (all models)
- [classify_rejections.py](classify_rejections.py), [run_lfm3_2048.py](run_lfm3_2048.py), [run_lfm3_16k.py](run_lfm3_16k.py), [run_hosted.py](run_hosted.py), [score.py](score.py), [compare_all.py](compare_all.py)
- Raw archives (gitignored): `data/phase30b/{30b-lfm3-2048-local.jsonl,30b-lfm3-16k-local.jsonl,30b-groq-gpt-oss-120b.jsonl,30b-gemini-gemini-3.1-flash-lite.jsonl,30b-gemini-gemini-4-hydrogen.jsonl}`
