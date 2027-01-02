# Phase 33A — LLM-Assisted Impact Discovery & Evidence Selection Report

**Branch:** `recovery/33a-intelligent-discovery` (from `recovery/32b-hierarchical-retrieval` @ `500e11b`)  
**Frozen baseline untouched:** `benchmark/phase32a/JUDGMENTS.json` (SHA-256 `015cc365…`), `benchmark/phase32a/*`, `benchmark/phase32b/*`, live Phase 28, and all **`41` remaining holdout PDFs**.  
**Zero compliance gap verdicts or amendments generated. Zero new infrastructure or embedding models.**

---

## Recommendation: **ADOPT `D_llm_plan_rerank` (with Gemini Flash Lite)**

LLM-assisted obligation interpretation + targeted query planning + deterministic RRF retrieval + **ID-only** relevance reranking (`D`) delivers a **decisive, measurable gain** over both the Phase 32B baseline (`A`) and pure deterministic per-policy retrieval (`B`) — **more than doubling section recall (`19.2% → 50.0%`), nearly quadrupling precision (`9.1% → 35.1%`), doubling policy recall (`25% → 50%`), cutting final evidence tokens by `35%`, with `0` hallucinated IDs and `0` relevant items discarded.**

Do **not** adopt Pipeline E's unconditional follow-up pass (it diluted the `2k`-token final budget on both hosted models), and do **not** use local `lfm3:1.7b` for multi-evidence JSON reranking (`0/13` selected).

---

## 1. Before / After Scorecard (Frozen 32A Judgments, Equal `2,000`-Token Final Budget)

Source: [results.json](results.json). Matched set: `4` obligations (`pair3_rule:N065`, `pair1_rule:N027`, `pair1_rule:N036`, `pair2_rule:N025`) × top-3 Stage-1 policies (`12` pairs, `26` frozen target sections). `lfm3:1.7b` subset: `2` obligations (`pair3_rule:N065`, `pair1_rule:N036`, `13` frozen target sections). *Provisional visual labels — NOT human-verified legal ground truth.*

### Gemini Flash Lite (`gemini-3.1-flash-lite`) — `44` reqs, `3` `429`s, `53,187` in / `26,392` out tok, `101.1 s`

| Pipeline | Recall (`2k` tok) | Precision | Policy Recall | FP Pol. | Discarded | Rec. vs B | Unsup. IDs | Avg Final Tok |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **A. `32b_two_stage_graph`** (global `K=10`) | `5/26` (`19.2%`) | `5/55` (`9.1%`) | `3/12` (`25.0%`) | `4` | `0` | — | `0` | `1,979` |
| **B. `per_policy_det`** | `6/26` (`23.1%`) | `6/63` (`9.5%`) | `4/12` (`33.3%`) | `3` | `0` | — | `0` | `1,987` |
| **C. `per_policy_rerank`** | `7/26` (`26.9%`) | `7/31` (`22.6%`) | `4/12` (`33.3%`) | `3` | **`0`** | `0` | **`0`** | `1,514` |
| **D. `llm_plan_rerank`** | **`13/26` (`50.0%`)** | **`13/37` (`35.1%`)** | **`6/12` (`50.0%`)** | **`2`** | **`0`** | **`+6`** | **`0`** | **`1,292`** |
| **E. `llm_plan_followup`** | `11/26` (`42.3%`) | `11/42` (`26.2%`) | **`6/12` (`50.0%`)** | **`2`** | **`0`** | **`+6`** | **`0`** | `1,441` |

### Groq `openai/gpt-oss-120b` (Matched 4 Obligations) — `77` reqs, `38` `429`s, `57,294` in / `29,421` out tok, `56.6 s` API time

| Pipeline | Recall (`2k` tok) | Precision | Policy Recall | FP Pol. | Discarded | Rec. vs B | Unsup. IDs | Avg Final Tok |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **A. `32b_two_stage_graph`** | `5/26` (`19.2%`) | `5/55` (`9.1%`) | `3/12` (`25.0%`) | `4` | `0` | — | `0` | `1,979` |
| **B. `per_policy_det`** | `6/26` (`23.1%`) | `6/63` (`9.5%`) | `4/12` (`33.3%`) | `3` | `0` | — | `0` | `1,987` |
| **C. `per_policy_rerank`** | `7/26` (`26.9%`) | `7/36` (`19.4%`) | `4/12` (`33.3%`) | `3` | **`0`** | `0` | **`0`** | `1,427` |
| **D. `llm_plan_rerank`** | **`10/26` (`38.5%`)** | **`10/37` (`27.0%`)** | **`5/12` (`41.7%`)** | **`2`** | **`0`** | **`+4`** | **`0`** | **`1,401`** |
| **E. `llm_plan_followup`** | `8/26` (`30.8%`) | `8/42` (`19.1%`) | **`5/12` (`41.7%`)** | **`1`** | `1` | `+3` | **`0`** | `1,522` |

### Local `lfm3:1.7b` (2-Obligation Subset) — `14` reqs, `0` `429`s, `15,455` in / `17,600` out tok, `345.8 s`

| Pipeline | Recall (`2k` tok) | Precision | Discarded | Unsup. IDs | Avg Final Tok |
|---|---:|---:|---:|---:|---:|
| **A / B (deterministic baselines)** | `2/13` (`15.4%`) | `2/25`–`2/30` | `0` | `0` | `1,992–1,997` |
| **C / D / E (`lfm3:1.7b`)** | **`0/13` (`0.0%`)** | `0/0` | **`4`** | `0` | `0` |

*Catalogue fix verified:* Under Phase 33A's strict rule (never group `institution="unknown"` solely by similar titles), `policy_families_after_strict_rule = {}` (`b08_pol_disc` and `pair2_policy` remain cleanly ungrouped until institution identity is verified).

---

## 2. Representative Successes & Failures

### Successes
1. **Query planning (`D`) drives the real leap — not reranking alone (`C`):** Going `B → C` only bumped recall by `+1` (`6/26 → 7/26`), whereas adding LLM obligation interpretation & targeted queries (`C → D`) jumped **`7/26 → 13/26` (`+6` recovered vs B)** on Gemini and **`7/26 → 10/26` (`+4`)** on Groq, with **`0` fabricated evidence IDs** and **`0` false drops**.
2. **Real cross-synonym discoveries beyond frozen labels** (logged separately in `results.json` under `unlabeled_potentially_valid_sample`):
   - `pair1_rule:N036` (`suo moto` compensation) → Gemini surfaced **`pair1_policy:N036`** (*"without any demand from customers"*), and Groq surfaced **`pair1_policy:N038`** (*"immediately credit when aware"*).
   - `pair3_rule:N065` (`76M` zero liability) → both Gemini & Groq surfaced **`pair3_policy:N051`** (reversal timeline for zero liability), and Groq surfaced **`pair3_policy:N020`** (third-party breach zero liability!).
   - `pair1_rule:N027` (failed tx TAT) → both surfaced **`pair1_policy:N051/N052`** (specific TAT & ₹100/day tables!).
   - *(Actual semantic precision of `D` is therefore higher than the strict frozen-label `35.1%`.)*

### Failures & Caveats
1. **Pipeline E (unconditional follow-up) hurt precision and recall under equal budget:** On both Gemini (`13/26 → 11/26`, prec `35.1% → 26.2%`) and Groq (`10/26 → 8/26`, prec `27.0% → 19.1%`, `1` false drop), expanding `per_policy_k` from `4 → 6` and adding a follow-up query pushed noisier items into the `2k`-token final cap.
2. **Groq free-tier rate limits:** Hit **`38` HTTP `429`s** across `77` calls (TPM pressure) vs. Gemini's **`3` `429`s** across `44` calls.
3. **Local `lfm3:1.7b` unusable for 12-item JSON reranking:** Emitted `17,600` completion tokens in `345.8 s` yet returned **`0/13`** selected IDs (discarded `4` real targets).
4. **`complete_obligation_coverage = 0/4` at `2k` final tokens:** A single `2k`-token cap spanning 3 policies still cannot hold all 6–7 target sections simultaneously — run Layer 4 compliance reasoning **per `(obligation, single policy)` package**, not one shared `2k`-token pool!

---

## 3. Deliverables & Next-Phase Recommendation

- **Service code:** [services/impact/discovery.py](../../services/impact/discovery.py), [services/impact/discovery_viewer.py](../../services/impact/discovery_viewer.py), tightened [services/impact/catalogue.py](../../services/impact/catalogue.py).
- **Tests:** `tests/test_discovery_33a.py` + `32B/32A/31D` suites — **`12 / 12` passed (`4.66 s`)**.
- **Local visual inspector (gitignored):** `F:/NewWorkspace/VoyagerAI-33a/data/phase33a/viewer/index.html` (Provision → Interpreted obligations → Search queries → Candidate policies → Retrieved → Selected → Remaining evidence gaps).
- **Next step (Phase 33B / Layer 4):** Move **`D_llm_plan_rerank` (Gemini Flash Lite primary; Groq secondary with lower concurrency)** into evidence-grounded **compliance reasoning + independent evaluator** on per-`(obligation, single policy)` packages, keeping `source_span_ids` / `evidence_id` verification mandatory and running a blind adjudication pass on the `41` untouched holdouts only once reasoning + evaluation are locked.
