# Phase 30B — Model Capability Isolation Report

**Branch:** `recovery/30b-model-comparison` (from `recovery/30-real-world-baseline` @ `14b341ea7c3229d05759764adbed410d061c1355`)  
**Phase 30 preserved unchanged?** Yes (`benchmark/phase30/*` untouched).  
**Production engine modified?** **No** (`services/`, `benchmark/phase27*`, `benchmark/phase28/*`, `apps/*`, `recovery/product-v1`, `main` untouched).  
**Subset lock:** [subset.json](subset.json) (27 frozen jobs from `data/phase30/batch.jsonl`, SHA-256 `0cdb794a6908e957c50ccc843fbe95830e174c82e3d0744c6c5186333b0c5c44`).

> **Provisional labels notice:** Scoring reuses locked Phase 30 provisional labels ([labels.json](../phase30/labels.json), SHA-256 `c14e97e2…`), which are **analyst-derived provisional labels, NOT human-verified legal ground truth**.

---

## Executive Summary

We can now cleanly separate **pipeline design defects** from **local `LFM3` capability limits**:

1. **Extraction collapse (`87.9%` rejected across Phase 30: `299 / 340` items) is primarily a PIPELINE bug, not model hallucination.** Only **`7 / 299` (`2.3%`)** rejected items were genuine hallucinations. **`146 / 299` (`48.8%`)** failed solely on global substring uniqueness (`ambiguous_match`, e.g., `"bank"`/`"customer"` appearing twice in a 1,000-char window), and **`40 / 299` (`13.4%`)** failed purely on formatting/`pypdf` spacing differences. **`143 / 299` (`47.8%`)** had a valid `action` rejected only because `actor` failed `cite()`.
2. **Compare collapse is primarily a MODEL reasoning defect — NOT just `max_tokens=1024`.** Doubling ONLY `max_tokens` from `1024 → 2048` on the 12 matched compare calls recovered only **`1 / 4`** truncated calls (`2b48e607` p.7 `76R`, stopped at `1,375` tokens). The other **`3 / 4`** still hit `2,048` tokens because LFM3 treated every sentence of the 3 retrieved **bank policy** passages as new "rule duties" and compared policy-against-policy! Role-swap rate stayed glued at **`61.5% → 61.1%`**, `insufficient` stayed at **`0`**, non-obligation false `gap`s stayed at **`5`**, and `₹ → ₦` persisted.
3. **Hosted model comparison (`Groq GPT-OSS 120B`, `Gemini`) is BLOCKED on missing credentials.** `GROQ_API_KEY`, `GEMINI_API_KEY`, and `GOOGLE_API_KEY` are unset in Process, User, and Machine env (and absent from all `.env*` files under `F:/NewWorkspace`). The locked 27-job `subset.json` is ready to replay identically once local credentials are supplied.

---

## 1. Comparative Scorecard (Predeclared 27-Job Matched Subset)

| Metric | LFM3 `1024` (Phase 30 baseline) | LFM3 `2048` (controlled compare only) | Groq `GPT-OSS 120B` | Gemini (free tier) |
|---|---:|---:|---|---|
| **Status** | Completed | Completed | **Blocked** (no `GROQ_API_KEY`) | **Blocked** (no `GEMINI_API_KEY`) |
| **Extraction acceptance (subset)** | Rule `6/39` (`15.4%`), Policy `1/9` (`11.1%`) | Same (0 extraction truncations in P30) | Blocked | Blocked |
| **Cross-page extraction (`3` windows)** | `12` raw → **`0` accepted** | Same | Blocked | Blocked |
| **Non-obligation extraction (`3` windows)** | `6` raw items emitted (headers/forms) | Same | Blocked | Blocked |
| **Compare calls completed (`stop`)** | `8 / 12` (`66.7%`) | `9 / 12` (`75.0%`) | Blocked | Blocked |
| **Compare truncated (`length`)** | **`4 / 12` (`33.3%`)** | **`3 / 12` (`25.0%`)** | Blocked | Blocked |
| **Total emitted findings** | `13` (`12 gap`, `1 aligned`, `0 insufficient`) | `18` (`16 gap`, `2 aligned`, `0 insufficient`) | Blocked | Blocked |
| **Rule quote valid (`cite()`)** | `5 / 13` (`38.5%`) | `6 / 18` (`33.3%`) | Blocked | Blocked |
| **Policy quote valid (`cite()`)** | `2 / 13` (`15.4%`) | `2 / 18` (`11.1%`) | Blocked | Blocked |
| **Role-swapped findings (`R↔P`)** | **`8 / 13` (`61.5%`)** | **`11 / 18` (`61.1%`)** | Blocked | Blocked |
| **Non-obligation false `gap`s (`p.1/13/14`)** | **`5`** | **`5`** | Blocked | Blocked |
| **`insufficient` abstentions emitted** | **`0`** (on 3 insufficient + 3 non-obl windows) | **`0`** | Blocked | Blocked |
| **Numeric conflicts caught (prose)** | `OBL-02` only (contradictory draft); `OBL-04` (`₹→₦`); `OBL-01`/`03` truncated | `OBL-02` (identical) + `OBL-03` partial (`2b48e607` `[0],[1]`, then 3 policy-self swaps); `OBL-04` (`₹→₦`); `OBL-01` still `length` | Blocked | Blocked |
| **Amendment / draft correctness** | `0` clean verified drafts (`OBL-02` kept *"90 days"*) | `0` clean verified drafts | Blocked | Blocked |
| **Currency corruption (`₹` → `₦`)** | `1` (`34cbebbc`) | `1` (`34cbebbc`) | Blocked | Blocked |
| **Tokens (12 compare calls)** | `10,170` in / `9,082` out (`avg 756.8`) | `10,170` in / `12,505` out (`avg 1,042.1`) | Blocked | Blocked |
| **Latency (12 compare calls)** | `230.0s` server (`19.17 s/call`) | `206.9s` server (`17.25 s/call`), `238.8s` wall | Blocked | Blocked |
| **Provider rate limits** | N/A (local offline Vulkan1) | N/A (local offline Vulkan1) | Blocked | Blocked |

*Note on latency:* All 8 calls that stopped ≤1024 tokens were **byte-identical** in token count and output between `1024` and `2048` (`535`, `689`, `417`, `472`, `921`, `476`, `522`, `954`), confirming clean controlled isolation. (`2048` server time was slightly faster per token because the fresh llama-server had no prior 118-call thermal/cache run.)

### Per-Call Outcome on the 4 Previously-Truncated Calls (`1024 → 2048`)

| Window | Category | `1024` | `2048` | Evidence |
|---|---|---|---|---|
| `4e6f20a8` (p.7 `76M`) | `numeric_conflict` | `length` (1024 tok) | **`length` (2048 tok, 8 findings, 9,574 chars)** | Emitted verbose policy-passage findings until cap. |
| `2b48e607` (p.7 `76R`) | `numeric_conflict` | `length` (1024 tok) | **`stop` (1,375 tok, 5 findings)** | `[0]` value-dated reversal + `[1]` credit-card shadow reversal, then **`[2],[3],[4]` swapped BoB Policy into `rule_quote`**! `0/5` policy quotes valid. |
| `aa5910c1` (p.6 `76L/76J`) | `aligned_duty` | `length` (1024 tok) | **`length` (2048 tok, 7 findings, 9,829 chars)** | Policy-self-comparison sprawl until cap. |
| `e22e3928` (p.6 `76H/76I`) | `insufficient_evidence` | `length` (1024 tok) | **`length` (2048 tok, 6 findings, 10,322 chars)** | Ended mid-way comparing BoB policy Table-3/alert registration against itself. |

---

## 2. Classification of All 299 Saved Phase 30 Extraction Rejections

Source: [rejection_classification.json](rejection_classification.json) (all `340` raw items across `70` rule + `48` policy windows: `41` accepted, **`299` rejected**).

### Mutually-Exclusive Item-Level Primary Bucket

| Bucket | Rule (`188`) | Policy (`111`) | Combined (`299`) | % of Rejections |
|---|---:|---:|---:|---:|
| **`ambiguous_match`** (duplicate substring in window) | 81 | 65 | **146** | **48.8%** |
| **`paraphrase`** (non-contiguous splice / rewording) | 54 | 29 | **83** | **27.8%** |
| **`formatting_difference`** (space/slash/hyphen/`pypdf` split) | 32 | 8 | **40** | **13.4%** |
| **`incorrect_actor_or_action_identification`** (word-clip / wrong window) | 17 | 6 | **23** | **7.7%** |
| **`genuine_hallucination`** (<45% content-token overlap) | 4 | 3 | **7** | **2.3%** |
| **Total** | **188** | **111** | **299** | **100.0%** |

### Key Field-Level Findings (Why Counts Are So High)
- **`actor` uniqueness bug dominates:** `actor` failed `cite()` on `166` rule items (`122` **`ambiguous_match`**) and `87` policy items (`76` **`ambiguous_match`**). **`143 / 299` (`47.8%`)** items had a **valid `action`** and failed because `actor` failed (`117` failed on `actor` alone!).
- **Honest nuance on `ambiguous_match`:** Not all 146 are good obligations — samples include repeated valid actors (`"Reserve Bank"`, `"bank"`, `"Customer"`) **and** weak/wrong role selections (`actor="EBT"`, `actor="Customer Protection Policy"`, `action="negligence"`). Allowing disambiguated duplicates alone would recover real duties *and* let some junk role labels through unless extraction role filtering also improves.
- **`formatting_difference`:** `40` rejected items (`32` rule, `8` policy) are **100% recoverable** by normalizing case, smart quotes, hyphen/slash spacing (`third- party`, `register/lodge`), and `pypdf` mid-word splits (`EBT s`, `t he`, `M echanisms`).
- **`word_boundary_clip` (`19` field hits, counted in `incorrect_actor_or_action_identification`):** Directly caused by character-offset sliding windows cutting mid-word (`"e the same meaning…"`, `"system malfunctions / security breaches / interna"`, `"ng transactions"`).
- **`genuine_hallucination` (`7` items):** Real errors — e.g., wrong circular date `"2017-06-06"` (actual July 6, 2017), absent verb `"receive"`, stray quote `'"'`, `"should not act fraudulently and \""`.

---

## 3. Span-ID Evidence Selection Assessment (Analysis Only)

Question: *Could replacing verbatim quote strings with source span IDs eliminate quotation reproduction errors?*

| Measured Failure Mode | Phase 30 / 30B Count | Eliminated by Span IDs? | Explanation |
|---|---:|---|---|
| Extraction `formatting_difference` (`pypdf`/slash/hyphen) | `40 / 299` items (`96` fields) | **Yes (100%)** | Code slices exact raw text from the chosen span ID. |
| Extraction `ambiguous_match` (repeated `"bank"`/`"customer"`) | `146 / 299` items (`261` fields) | **Yes for uniqueness** (not role errors) | Span IDs disambiguate occurrence #1 vs #2 directly; model can still pick wrong role like `"EBT"`. |
| Extraction `paraphrase` / splice | `83 / 299` items (`97` fields) | **Yes for reproduction** | Forces selecting contiguous source spans (or array of IDs for split duties). |
| `word_boundary_clip` | `19` field hits | **Yes — if sentence/clause-aligned** | Requires replacing fixed char-offset slicing with sentence/clause segmentation. |
| Compare near-verbatim quote misses (≥80% overlap, `...` splices, typos) | `30 / 39` policy, `7 / 33` rule | **Yes (100%)** | Eliminates verbatim reproduction errors completely. |
| Currency corruption (`₹` → `₦`) | `1` finding (`34cbebbc`) | **Yes in quotes; NO in `draft`/`reason`** | Free-text drafts still need numeric/symbol verification. |
| **Role swaps (`R ↔ P`)** | **`61.5%` (`1024`), `61.1%` (`2048`)** | **Structurally enforceable!** | Disjoint namespaces (`R-p07-c03` vs `P-p05-c02`) + schema validation reject cross-document IDs immediately (though won't stop picking the wrong `R-*` or `P-*` span). |
| **Compare token bloat / truncation** | `34 / 57` (`1024`), `3 / 12` (`2048`) | **Substantial reduction** | Outputting short IDs instead of copying 400–800-char verbatim quotes sharply cuts decode tokens; still won't stop emitting 6–8 spurious findings without model/prompt fixes. |
| **Reasoning errors** (`0` `insufficient`, p.1/14 false `gap`s, contradictory `OBL-02` draft) | Majority of findings | **NO** | Span IDs solve grounding and formatting, **not** legal judgment, abstention, or draft quality. |
| **Multi-page window skipping** (`13` windows) | `OBL-01`, `OBL-03`, `OBL-24` | **NO (orthogonal)** | Requires cross-page clause segmentation before comparison. |

**Bottom line:** Source span IDs are a **high-leverage pipeline upgrade** — especially with **disjoint `R-*` / `P-*` ID namespaces** and **sentence/clause-aligned chunking** — because they directly eliminate the `48.8%` `ambiguous_match` + `13.4%` `formatting_difference` + `37/72` near-verbatim quote failures + `19` mid-word window clips **and** structurally block `R ↔ P` role swaps. They do **not** fix semantic reasoning, abstention, or contradictory drafts; those require a stronger model and/or cleaner single-duty compare prompts.

---

## 4. Recommended Fix Priority (Strictly Evidence-Backed)

1. **Unblock hosted model comparison FIRST (`Groq GPT-OSS 120B` & `Gemini`) on locked [subset.json](subset.json)** — zero code changes; confirms whether a stronger model eliminates the `61%` role swap, `0` `insufficient` abstention, non-obligation false `gap`s, `₹ → ₦`, and contradictory drafts.
2. **Replace fixed char-offset windows + verbatim quote copying with sentence/clause-aligned span IDs (`R-*` / `P-*` disjoint namespaces)** — fixes `ambiguous_match` (`48.8%`), `formatting_difference` (`13.4%`), `word_boundary_clip` (`19` hits), near-verbatim quote misses (`37` compare findings), structural `R ↔ P` role swaps, and slashes compare output tokens.
3. **Decouple non-duty pages & cross-page clauses** — handle multi-page boundary duties (`13` skipped windows) and filter headers/signatures/forms before compare.
4. **Fix numeric/currency/draft consistency checks** — catch contradictory drafts (like `OBL-02` retaining *"90 days"*) and currency symbol substitutions (`₹ → ₦`). *(Keep existing strict release guards intact throughout.)*

---

## 5. Reproduction Files

- Protocol & blocker log: [PROTOCOL.md](PROTOCOL.md)
- Locked 27-job subset: [subset.json](subset.json)
- Comparative scorecard: [results.json](results.json)
- All-299 rejection classification: [rejection_classification.json](rejection_classification.json)
- Scripts (engine unchanged): [classify_rejections.py](classify_rejections.py), [run_lfm3_2048.py](run_lfm3_2048.py), [score.py](score.py)
- Raw local outputs (gitignored): `data/phase30b/{30b-lfm3-2048-local.jsonl,30b-lfm3-2048-local.log,lfm3_2048_timing.json}`
