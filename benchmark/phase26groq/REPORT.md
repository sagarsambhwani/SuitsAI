# Phase 26B · Groq replay

**Qwen3.8 27B located 45 of 46 required lines, but only one of ten cases was fully correct.** It often selected too much context. In the seven cases that actually contained a condition it never labeled exactly the required set of condition lines.

[Protocol](PROTOCOL.md) · [Frozen local comparison](../phase26b/REPORT.md) · [Source windows and reference labels](../phase26b/cases.json) · [Recorded replies](responses.jsonl) · [All scores](results.json)

## Same ten windows, one more model

| Model | Required evidence | Extra evidence | Exact evidence | Condition lines | Exception lines | Fully correct |
|---|---:|---:|---:|---:|---:|---:|
| LFM3 1.7B | 33/46 | 94 | 0/10 | 4/17 | 1/9 | 0/10 |
| Qwen3.5 2B | 34/46 | 39 | 0/10 | 7/17 | 0/9 | 0/10 |
| Qwen3 4B | 38/46 | 23 | 1/10 | 3/17 | 1/9 | 0/10 |
| **Groq Qwen3.8 27B** | **45/46** | **14** | **3/10** | **14/17** | **6/9** | **1/10** |

The fractions for lines show recall. Of the 59 lines the hosted model selected as evidence, 45 matched the reference (76%). Of 31 lines labeled conditions, 14 matched (45%). All six lines it labeled exceptions matched, but it missed three others. It identified the complete exception set in two of four positive cases. No nonexistent line IDs were returned. The format restricts answers to IDs, so this cannot measure free-text hallucinations.

## Where it failed

| Case | Mismatch with frozen labels |
|---|---|
| C01 | Included two extra lines and missed the date exception for cheque corrections. |
| C02 | Selected the right evidence and omitted the staffing condition from its labels. |
| C03 | Selected the full deadline passage and missed the excluded days as exceptions. |
| C04 | Fully correct. This single-line rule was also solved by returning the highlighted line alone. |
| C05 | Missed the shared introduction that identifies the amended provision. |
| C06 | Included part of a neighboring duty and overextended the condition. |
| C07 | Included four example lines. Correctly marked the exception. |
| C08 | Included three earlier lines in the evidence and condition. |
| C09 | Captured the exception but assigned the condition to the wrong lines. |
| C10 | Included a standalone list marker. This single extra line cost exact credit. |

Six cases contained every required evidence line plus extras. One omitted a required line. Exact matching penalizes both an extra list marker and an omitted qualifier. The results support testing this model for **suggesting evidence for human review**. Keep automatic interpretation disabled. A useful follow-up would separate choosing complete passages from explicitly labeling triggers and exceptions, using new documents and independent reviewers.

## Execution and limits

- Commit `7f0020f` fixed the hosted adapter before inference. It imported the existing message builder, JSON schema and scoring functions. PDF hashes, window hashes and messages matched all three archived arms. Only the original public excerpts and task instructions were sent to Groq. No full PDFs, case labels or answer keys were supplied.
- The model was `qwen/qwen3.8-27b` with [strict structured outputs](https://console.groq.com/docs/structured-outputs) and [reasoning disabled](https://console.groq.com/docs/reasoning), seed 42, temperature zero and 384 output tokens. The provider controls the context window, tokenizer, backend and hardware. This comparison cannot isolate the effect of parameter count.
- All ten scored requests and two synthetic warm-ups completed normally. No retries or repairs. Scored calls used 4,159 input and 441 output tokens. Median client latency including network time was 0.77 seconds (0.43–2.01). Warm-ups took 2.37 and 0.50 seconds. The seven-second pacing interval is excluded. Hosted memory was unavailable. This is one pass over varied inputs.
- These are previously exposed, single-curator examples from nine PDFs. The model received a highlight in a preselected passage. This tests context selection and role assignment. It does not test retrieval across whole PDFs, independent legal review or end-to-end policy comparison.

The combined document and Phase 25–26 suites passed 161 tests with one existing configuration warning for `asyncio_mode`. No application behavior changed.

## Recheck offline

```powershell
python -m benchmark.phase26groq.audit
python -m pytest -q benchmark/phase26groq
python -m benchmark.phase26groq.audit --pdf-folder downloads
```

The last check uses the nine original PDFs named by source ID. Running `python -m benchmark.phase26groq.run downloads` also checks the inputs locally. Only the explicit `--send` option sends excerpts, prompts for credentials if needed and requires a new output path. Any repeat is a regression run.
