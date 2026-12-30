# Phase 26B · Local models selecting evidence

**Keep all three models out of automatic evidence selection.** Each scored 0/10 when a case required the exact evidence, condition and exception line sets. Even scoring the passage alone, only Qwen3 4B achieved one exact match. This is a diagnostic of one task format and prompt on a small sample.

## What came back

| Model | Exact evidence | Required lines found | Extra evidence lines | Condition lines found | Exception lines found | Full match |
|---|---:|---:|---:|---:|---:|---:|
| LFM3 1.7B | 0/10 | 33/46 | 94 | 4/17 | 1/9 | 0/10 |
| Qwen3.5 2B | 0/10 | 34/46 | 39 | 7/17 | 0/9 | 0/10 |
| Qwen3 4B | 1/10 | 38/46 | 23 | 3/17 | 1/9 | 0/10 |
| Focus line only | 1/10 | 10/46 | 0 | 0/17 | 0/9 | 1/10 |
| Entire window | 0/10 | 46/46 | 79 | 0/17 | 0/9 | 0/10 |

Seven cases contained a condition and four contained an exception. No model labeled the full condition set exactly in any of those seven, or the full exception set in any of those four. Extra condition / exception IDs were 20 / 10 for LFM3, 45 / 0 for Qwen3.5 and 7 / 0 for Qwen3. Selecting only the focus happened to solve the one self-contained case, C04. These controls show why recall or strict success alone can be misleading.

- **LFM3** included every required line in seven cases by frequently selecting excess material. It returned 43 nonexistent evidence IDs across two cases. On C07 it gave IDs 39 through 80 for a 14-line window.
- **Qwen3.5** reached the output cap on C05 and scored zero there. Its nine usable responses contained no out-of-window IDs. It selected every required line in five cases, always with extras.
- **Qwen3** included every required line in four cases and returned no out-of-window IDs. On C03 it selected all eight correct lines but missed the exception for excluded days. It recovered the most individual required lines while still omitting some evidence in six cases.

### Case matrix

A minus counts missing evidence lines and a plus counts extra evidence IDs, including invented IDs. “Role error” means that the evidence set was exact but its classification failed. Generate the table with `python -m benchmark.phase26b.matrix`.

| Case | LFM3 1.7B | Qwen3.5 2B | Qwen3 4B |
|---|---:|---:|---:|
| C01 | +8 | +8 | −1 / +2 |
| C02 | +10 | −2 / +2 | −1 / +2 |
| C03 | +6 | +2 | Role error |
| C04 | +8 | +10 | −1 / +3 |
| C05 | +9 | Invalid | −1 / +1 |
| C06 | +4 | −2 / +0 | +2 |
| C07 | −5 / +42 | +9 | +4 |
| C08 | −6 / +0 | +7 | +7 |
| C09 | +4 | −2 / +0 | −2 / +0 |
| C10 | −2 / +3 | −4 / +1 | −2 / +2 |

### Local cost

| Model | Completed normally | Time in seconds, min / median / max | Two warm-ups in seconds | Model allocation / GPU share, MiB |
|---|---:|---:|---:|---:|
| LFM3 1.7B | 10/10 | 2.09 / 2.73 / 4.89 | 20.48, 20.91 | 1,186 / 1,186 |
| Qwen3.5 2B | 9/10 | 1.55 / 2.61 / 5.01 | 34.16, 31.52 | 1,656 / 1,656 |
| Qwen3 4B | 10/10 | 8.35 / 10.74 / 20.95 | 51.72, 52.93 | 3,967 / 2,197 |

The time distribution covers normally completed requests after warm-up. Including the truncated 9.10-second answer changes Qwen3.5's median to 2.77 seconds. On this GTX 1650 (4 GB VRAM, 8 GB system RAM), Ollama 0.40.25 placed 21 of 37 Qwen3 4B layers on the GPU. Its median generation time was 8.11 seconds. Allocation data comes from the local server, with no peak memory measurement. Host load and model switching make speed comparisons tentative.

### Decision

A model selecting arbitrary line numbers can lose the highlighted text itself. Next, test a different representation on **fresh** sections. Preserve the original excerpt and offer intact paragraphs or list items with their parents as candidates. Ask the model to identify relevant qualifications and point to their exact words. Score citation fidelity, missing qualifiers and unrelated additions separately. Compare with a simple paragraph baseline and one stronger reference model if available. Have independent reviewers mark acceptable boundaries before inferring whether model size or line selection was the limiting factor.

The audit verified PDF hashes, all 10 window hashes, identical messages across models and a complete 30-request record. The 153-test run covered the Phase 25 and 26 suites plus document tests, with one configuration warning for `asyncio_mode`. These tests check the software and scoring. Model accuracy is reported above.

## What this measures

We gave every model a short excerpt and the same numbered lines from its page. It had to choose the lines that complete the requirement and identify conditions and exceptions within them. A line can play more than one role. This isolates how a model selects context **after** someone has located a passage. It does not test finding every obligation in a PDF, cross-page reasoning, correctness of a legal interpretation or the live review application.

### Case selection

Ten windows from nine PDFs, chosen before inference for varied wording, nearby duties and qualifications. Four bank examples, four RBI examples and two US regulatory examples. The oldest and newest document versions were not compared. No PDF or extracted page is committed. [Source URLs, hashes and failed downloads](sources.json) · [Focus, page, interval and reference line sets](cases.json) · [Exposure record](../exposure/phase26b.json).

| Case | Source and PDF page | Context challenge |
|---|---|---|
| C01 | DCB, p. 3 | Two separated exclusions around advice on cheque corrections |
| C02 | RBI 13635, p. 7 | A staffing condition and a separate independence duty |
| C03 | US §1024.35, p. 2 | Trigger and excluded days for acknowledging receipt |
| C04 | J&K Bank, p. 7 | One standalone line surrounded by unrelated rules |
| C05 | RBI 13714, p. 1 | Shared lead-in and two distinct substitutions |
| C06 | Deutsche Bank, p. 4 | Written notice only in a particular circumstance |
| C07 | RBI 13642, p. 14 | Authentication scope, qualification and mandatory specification |
| C08 | US §1002.9, p. 2 | A timely response split across short, hyphenated lines |
| C09 | Deutsche Bank, p. 5 | A carve-out and a separate eligibility limit |
| C10 | RBI 13680, p. 2 | Two similar date amendments with a common introduction |

The candidate files were compared by SHA-256 against 200 distinct earlier PDF files in local experiment folders. The selected files were also checked against the exposure ledger. Different hashes do not rule out related circulars, similar wording or exposure during model training. This was a single-curator diagnostic using extracted text. No second reviewer independently labeled the cases. Some boundaries are debatable, particularly how much surrounding text belongs to the same rule. The bank pages and regulations are separate test items.

### Experiment controls

The [protocol](PROTOCOL.md) was committed at `38f5986`. Commit `a31c8a1` fixed the source hashes, window hashes, reference labels, model digests, prompt, output schema, runner and scoring before the first scored request. No prompt variants or retries. The earlier practice request used unrelated fictional text. All scores use the original three models and their installed quantizations.

- PyMuPDF 1.28.2 emitted each page's text in its default order. Strip line edges, drop empty lines and count from one. Each window starts a new line count. Labels and model selections are relative to that window. Each request carries the excerpt, the numbered window and the shared task. No answer IDs or case identifiers were sent as instructions.
- Ollama served only on loopback with cloud disabled. The runner used an 8,192-token context, 384-token output cap, temperature zero, seed 42, JSON schema and thinking disabled. All five first-half cases ran in order on LFM, then Qwen3.5, then Qwen3. The second half reversed model order. Each block started with a synthetic warm-up and finished with an unload request. There were 30 scored requests plus six warm-ups.
- Exact evidence requires the complete reference set without extras. Full correctness additionally requires both role sets. Order and duplicates do not affect set scores. A stopped but malformed answer, exhausted budget or failed request earns no credit, including for empty roles. Invalid outputs supply no predicted lines and contribute all missed reference lines. Extra lines and invented IDs count distinct IDs per case and role in usable answers. Invented IDs are a subset of extras. A real line in the wrong role is unsupported for that role. ID selection prevents free-text generation, so this cannot estimate free-text hallucinations.
- Timings are client wall time around the local chat request. No PDF parsing or separate allocation query is included. Allocation is the model size and GPU share reported by Ollama after the call, not peak process RAM. Host memory available before and after each request is recorded separately. A single pass, host contention, cache state and output lengths limit speed comparisons.

## Recheck the results

```powershell
python -m benchmark.phase26b.audit
python -m pytest -q benchmark/phase26b
python -m benchmark.phase26b.audit --pdf-folder downloads
```

The first two commands use committed data. The last requires selected original PDFs named `<source>.pdf`. It checks the source bytes, page windows and each prompt hash. [Recorded responses](responses.jsonl) include the model's line IDs and timing. [Results](results.json) list each missed and extra line. Any repeat on these exposed cases is a regression run. Use fresh families and independent review for a new blind evaluation.
