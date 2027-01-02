# Phase 30B — Model Capability Isolation Protocol

**Branch:** `recovery/30b-model-comparison` (branched from `recovery/30-real-world-baseline` @ `14b341ea7c3229d05759764adbed410d061c1355`)  
**Status:** Locked **before** any Phase 30B inference run. Phase 30 baseline (`benchmark/phase30/*`) and production engine (`services/`, `benchmark/phase27*`, `benchmark/phase28/*`, `apps/*`) are unchanged.

## Objective

Separate **model capability limits** (local `LFM3`) from **pipeline design limits** (extraction `cite()` strictness, `pypdf` artifacts, `max_tokens=1024`, single-page filter, quote reproduction vs. span IDs) using frozen Phase 30 inputs, provisional labels, prompts, schemas, and scoring.

## Predeclared Matched Diagnostic Subset (`subset.json`)

**Locked `subset.json` SHA-256:** `0cdb794a6908e957c50ccc843fbe95830e174c82e3d0744c6c5186333b0c5c44`  
**Source:** Frozen `data/phase30/batch.jsonl` (RBI 2026 Third Amendment Directions vs. Bank of Baroda 2023 Customer Protection Policy).

| Category | Stage | Count | Windows |
|---|---|---:|---|
| Rule obligation extraction | `rule` | 6 | `f457a376` (p.5 `76C`), `6b76b7b8` (p.6 `76H/I`), `ea4fb811` (p.7 `76M`), `54d50997` (p.7 `76Q`), `ccc4bd42` (p.8 `76T(1)`), `db5354eb` (p.11 `76U`) |
| Cross-page duties | `rule` | 3 | `1eccadce` (`[5,6]` `76G`), `ef635376` (`[6,7]` `76L/M`), `4696cbad` (`[7,8]` `76R`) |
| Non-obligation extraction | `rule` | 3 | `0f2180ba` (p.1 header), `c180ef73` (p.13 Annex II(2)), `e3955e8c` (p.14 cert/sig) |
| Policy extraction | `policy` | 3 | `8134f8e7` (p.4 3rd-party breach), `4a14718f` (p.5 shadow rev / 90d SLA), `af356df5` (p.9 Table-3/4) |
| Numeric conflicts | `compare` | 4 | `4e6f20a8` (p.7 `OBL-01`), `a4bd68ec` (p.7 `OBL-02`), `2b48e607` (p.7 `OBL-03`), `34cbebbc` (p.8 `OBL-04`) |
| Aligned duties | `compare` | 2 | `f581ef06` (p.5 `OBL-09/10`), `aa5910c1` (p.6 `OBL-21/23`) |
| Insufficient evidence | `compare` | 3 | `e22e3928` (p.6 `OBL-14/15`), `4af0efb2` (p.11 `OBL-19`), `b0e73007` (p.11 `OBL-20`) |
| Non-obligation compare | `compare` | 3 | `515b0f45` (p.1 header), `1f68b1a1` (p.13 Annex II(2)), `43c6f11a` (p.14 cert/sig) |
| **Total** | | **27** | 12 rule extract + 3 policy extract + 12 compare |

> Note: Provisional labels (`benchmark/phase30/labels.json`, SHA-256 `c14e97e275a2e502a4f119fbae82b97738667ac3c04831e47ae5ed8bb2775501`) remain **analyst-derived provisional labels, NOT human-verified legal ground truth**.

## Provider Credential Check

- Initially unset in Process, User, Machine env and `.env*` files. Subsequently supplied locally into gitignored `data/phase30b/.env.hosted` (never logged, printed, or committed; owner reminded to rotate keys).
- Completed: Groq `openai/gpt-oss-120b` (`27/27`, `max_completion_tokens=4096`), Gemini `gemini-3.1-flash-lite` (`27/27`, `maxOutputTokens=4096`), Gemini `gemini-4-hydrogen` (partial `5/27`, cancelled due to `84s/call` latency), and local `LFM3` (`1024`, `2048`, and `-c 16384` / `4096` on the 4 previously-truncated calls).
- `OpenRouter` probed `200` (`is_free_tier: True`) and was held unused because Groq and Gemini completed the full 27-job subset.

## Independent Local Experiments Executed

1. **Saved Phase 30 baseline (`LFM3`, `max_tokens=1024`)** — sliced to the exact 27-job matched subset.
2. **Controlled `LFM3` compare budget experiment (`max_tokens=2048`)** — ONLY `max_tokens` changed from `1024` to `2048` on the 12 compare jobs; context window (`-c 8192`), prompts, schemas, weights, `temperature=0`, `seed=26`, and Vulkan1 flags identical.
3. **Exhaustive extraction rejection audit** — all `299` saved Phase 30 rejected extraction items (`188` rule + `111` policy) classified into `genuine_hallucination`, `paraphrase`, `formatting_difference`, `ambiguous_match`, and `incorrect_actor_or_action_identification`.
4. **Source span-ID evidence selection assessment** — analysis only (no engine edits), grounded directly in Phase 30 failure counts.
