# Phase 31A — Pre-Change Overfitting Audit of `benchmark/phase31p/`

Audited **before modifying any prototype code**. Branch: `recovery/31a-generalization` (from `c7b71a688411adfb3beb2e9f271f2311edc3266e`).

## 1. `benchmark/phase31p/pipeline.py` — Severity: **HIGH**

| Lines | Finding | Category | Impact Beyond RBI/BoB |
|---|---|---|---|
| L234–242 | `target_labels = {'76C', '76D', ..., '76V'}`, `n['id'] == 'R-N036'`, `'shall not levy any charges'` | **Hardcoded clause numbers / vocabulary / manual selection** | **Selects `0` clauses** on any regulation not numbered `76C`–`76V`. |
| L12–14 | Hardcoded `data/phase31p`, `ENV_FILE`, unused `LABELS_FILE` | Hardcoded paths | Tied to Phase 30/30B layout (`LABELS_FILE` not read into inference — no direct answer leak). |
| L76 | `EVAL_PROMPT` uses RBI/BoB examples (`"5 calendar days vs 8 working days"`, `"keeping '90 days'"`) | **Expected-answer anchoring in prompt** | Biases evaluator toward exact Phase 30 numbers instead of general numeric/unit equivalence. |
| L63–69 vs L72–82 | `COMPARE_PROMPT` says *"use `insufficient` when absent in policy"*; `EVAL_PROMPT` omits that rule | **Inconsistent verdict definitions** | Caused `15 / 20` false evaluator rejections in Phase 31 prototype. |
| L24–25 | `STOP` includes `'bank'`, `'banks'`, `'customer'`, `'customers'`, `'ebt'`, `'ebts'` | Domain vocabulary | Fine for banking, though `'ebt'`/`'ebts'` is EBT-topic specific (may weaken retrieval on unrelated circulars). |
| L145 | `word_map` only covers `{three, four, five, seven, eight, thirty, forty-five, sixty, ninety}` | Partial numeric normalization | Misses `one`, `two`, `six`, `ten`, `fourteen`, `fifteen`, `twenty`, etc., and ignores missing required numbers/days in drafts. |
| L179–185 | `deterministic_verify` only checks `d_money - r_money` and `d_days - r_days` | Incomplete bounds check | Flags valid calculated numbers, misses omitted mandatory limits or `calendar` ↔ `working` swaps. |

## 2. `benchmark/phase31p/reconstruct.py` — Severity: **MEDIUM**

| Lines | Finding | Category | Impact Beyond RBI/BoB |
|---|---|---|---|
| L12–13 | Hardcoded `RULE_PDF` and `POLICY_PDF` | Hardcoded paths | Single pair only. |
| L18 | `RE_CLAUSE` includes `Scenario\s*\d+:?` and lacks `1.1`, `1.2.3`, `(1)`, `(a)` decimal/alpha styles | Document-specific numbering | Misses decimal-numbered policies (e.g., `4.1.2`), sub-clauses `(1)`/`(a)`, and Roman/alpha lists. |
| L20 | `RE_HEADING` hardcodes `DA\.\d+` | RBI-specific heading style | Misses `Section`, `Part`, `Schedule`, `Appendix`, `Article`, `Clause`. |
| L71 | `is_header_or_footer` hardcodes `updated:\s*[a-z]+\s+\d{4}` | BoB-specific header text | Won't generalize to other banks' running headers. |
| L115 | `mid_garble` regex hardcodes Phase 30 typos `EBT s|t he` | Document-specific heuristic | Should be generic character/spacing ratio, not literal words. |
| L116 | `ocr_needed` is detected **but no OCR engine is implemented** | Missing capability | Scanned/image pages will silently return empty/garbage text. |
| L178 | Reading order sorts `(round(y/6)*6, x)` | Single-column assumption | Interleaves left and right columns on multi-column PDFs. |
| L235 | Clause split regex hardcodes `DA\.\d+` and `Customer` | RBI/BoB vocabulary | May miss splits or over-split on other banks. |
| L259–266 | `pending_table_caption` matches any line `<260` chars starting with `Table N` | Over-eager caption match | Caused `P-N022` (p.6 blocking table) to inherit `"Table 3"` from an earlier prose sentence (`"Table 3 of Annexure 1..."`). |
| L308 | `starts_cont` hardcodes `Customer (?:Right|Liability|Obligation)` | BoB-specific continuation | Only helps BoB policy layout. |
| L325–340 | Footnotes not modeled separately (`HAS_FOOTNOTE` absent) | Missing structural type | Superscript/bottom-page footnotes get merged as prose or dropped as footers. |
| L343–371 | `REFERENCES` only matches `paragraph X`, `Table N`, `Annex X` | Narrow ref patterns | Misses `Section X`, `Clause X`, `Rule X`, `Item X`, `Schedule X`, `Appendix X`. |

## 3. `benchmark/phase31p/score_compare.py` — Severity: **HIGH (scoring inflation risk)**

| Lines | Finding | Category | Impact |
|---|---|---|---|
| L14–39 | `obl_map` is **manually hardcoded strings** instead of computed from `phase31p_run.json` | **Manual scoring / non-reproducible** | Cannot scale and risks human confirmation bias. |
| L49–58 | Evaluator rejection bucket hardcodes `f['rule_label'] == '76M'` and labels every empty-policy `insufficient` as rubric mismatch | **Hardcoded audit logic** | Inflates "explained rejections" without checking actual text on unseen pairs. |
| L69–72 | `layer3_checks` hardcodes `R-N041`, `R-N045`, `R-N046`, `R-N049`, `P-N019`, `P-N015`, `P-N009` | Hardcoded internal node IDs | Breaks completely on any other PDF pair or after any reconstruction change. |

## Summary Verdict

The **architecture** (deterministic reconstruction → structural graph → disjoint span IDs → hybrid retrieval with ref expansion → reasoning → verification/evaluator) is sound, **but the `phase31p` code itself is heavily overfit to RBI 2026 vs. BoB 2023 in clause selection (`target_labels`), scoring (`score_compare.py`), and several regexes in `reconstruct.py`.**

Per Phase 31A rules, the frozen prototype will be evaluated **unchanged first** (reporting the literal `0`-clause result of `target_labels` alongside a thin generic-clause runner), and after the baseline, ONLY the three approved fixes will be applied:
1. Consistent reasoner/evaluator verdict definitions (keeping `insufficient` / absence distinct from confirmed `gap`).
2. Generic sub-clause segmentation (`(1)`, `(2)`, `(a)`, `(b)`, decimal `1.1`).
3. Standalone table caption association (no prose-sentence capture).
