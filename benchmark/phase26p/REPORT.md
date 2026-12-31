# Phase 26P | Multiple actions in one passage

Groq matched five complete passages out of eight. All three missed reference actions were permissions embedded inside longer clauses. The local model matched the two straightforward passages about forms and registers. These are results on a small hand-picked sample with provisional labels.

| Measure | LFM3 1.7B | Groq Qwen3.8 27B |
|---|---:|---:|
| Complete passages | 2/8 | 5/8 |
| Located actions | 13/18 | 15/18 |
| Correct labels among located actions | 8/13 | 15/15 |
| Actor matches among located actions | 10/13 | 15/15 |
| Explicit exceptions matched | 0/4 | 4/4 |
| Actions passing every check | 6/18 | 15/18 |
| Missing separate required action | 2/8 | 0/8 |
| Non-duties called required among located actions | 5 | 0 |
| Unmatched predictions labelled required | 5 | 2 |
| Abstentions / invalid responses | 1 / 0 | 0 / 0 |

## Inspecting the misses

- **1006.42**. Groq found the debt collector's notice duty. It treated the act of sending as another duty and combined noncontiguous words into a second extra prediction. It missed the separate consumer option to keep and access the disclosure under the provisional labels. This is also a plausible description of the required form of delivery. Independent review would help decide how to label it.
- **1007.103**. Groq captured the prohibition with its small-institution exception. It missed the authority to delegate described inside the preceding list item.
- **1022.30**. Groq found both creditor options but missed the consumer's ability to supply information on the form.
- **1024.37**. The local model marked the restriction on including additional information as required. Read together with the missing exception, the output could reverse the meaning.

LFM3 produced two merged spans, three non-verbatim or empty spans and one unmatched fragment. Groq produced one unmatched fragment and one non-verbatim span. Unmatched claims need inspection before counting any as invented legal duties. A matching anchor establishes partial textual support only. Conditions, dates, cross-references and applicable versions are outside the score.

## Scope and replay

[2024 US Title 12, volume 8](https://www.govinfo.gov/content/pkg/CFR-2024-title12-vol8/xml/CFR-2024-title12-vol8.xml) supplied the [frozen paragraphs](cases.json). Both models received identical passages and instructions. Scope differs from 26O because this phase also asks for actors and exceptions. No production changes. No inference about complete documents or RBI performance.

[Protocol](PROTOCOL.md) | [Local output](26p-local.jsonl) | [Groq output](26p-groq.jsonl) | [Per-action checks](results.json)

Run `python -m benchmark.phase26p.audit` to recount saved outputs and `python -m pytest -q benchmark/phase26p` to verify the scorer. For fresh inference use the Phase 26L environment and unused output paths with `python -m benchmark.phase26p.run local` and `python -m benchmark.phase26p.run groq`.

Next compare the current prompt with a second pass that looks for missed actions by other parties. Use fresh public passages on both models and count additional correct actions, new false duties and lost exceptions.
