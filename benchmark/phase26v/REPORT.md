# Phase 26V | Does explicit evidence help comparison?

Groq corrected two public cases and LFM3 corrected one. Neither lost a correct verdict. Both still flagged a conflict after correctly identifying that different parties owed different responses. Keep the structured format for experiments. No application changes.

| Measure | Local prior | Local structured | Groq prior | Groq structured |
|---|---:|---:|---:|---:|
| Published excerpts correct | 0/5 | 1/5 | 2/5 | 4/5 |
| Fictional controls correct | 3/5 | 3/5 | 4/5 | 4/5 |
| Conflicts detected, all fictional | 3/3 | 3/3 | 3/3 | 3/3 |
| False gaps | 7 | 6 | 4 | 2 |
| Correctly deferred | 0/4 | 0/4 | 1/4 | 2/4 |
| Verified quote pairs | 10/10 | 10/10 | 10/10 | 10/10 |

No invalid, truncated or unsupported aligned answers. Across ten calls per arm Groq used 583 completion tokens with the previous prompt and 1,273 with structured output. Each comparison still uses one request.

## Evidence versus decision

| Structured answer | LFM3 1.7B | Groq Qwen3.8 27B |
|---|---:|---:|
| Rule actor / action / deadline, each out of ten | 10 / 10 / 10 | 10 / 10 / 10 |
| Policy actor / action / deadline, each out of ten | 7 / 7 / 9 | 9 / 10 / 9 |
| All fields passed, verdict correct | 2 | 7 |
| All fields passed, verdict wrong | 1 | 1 |
| Incomplete fields, verdict correct | 2 | 1 |
| Incomplete fields, verdict wrong | 5 | 1 |

- **Case 4, fictional.** Both models identified the firm as responsible for responding to the complaint and the customer as responsible for replying to a decision. Both chose gap. There is no evidence here of when the firm will respond. The six fields passed yet the decision failed.
- **Case 8, published.** Groq attached the 30-day condition for a delay to the promise to explain the delay. The excerpt specifies no deadline for the explanation. Both models called a gap.
- **Cases 5 and 6, published.** Groq distinguished account credit from error determination after adding the fields. Both models corrected the ordinary response time comparison for Sydney.
- **Case 1, published.** Groq correctly deferred but named the party requesting confirmation instead of the party sending it. Field checks allow surrounding context and do not prove complete semantics.

## Scope and replay

The [protocol](PROTOCOL.md), [reference labels](cases.json) and [runner](run.py) were committed before inference. The two author summaries isolate ordinary time limits under [US Regulation E](https://www.law.cornell.edu/cfr/text/12/1005.11) and [ASIC RG 271](https://download.asic.gov.au/media/3olo5aq5/rg271-published-2-september-2021.pdf#page=21). Excerpts came from [Farm Bureau Bank](https://www.farmbureau.bank/FarmBureauBank/media/PDFs/Regulation-E-Error-Resolution-Notice.pdf#page=1), [Central Pacific Bank](https://www.cpb.bank/media/5oraapcp/electronic-fund-transfers.pdf#page=3), [Premier](https://www.premierbanking.bank/reg--e-and-error-resolution), [Bank of China Sydney](https://pic.bankofchina.com/bocappd/australia/202502/P020250227628706654415.pdf#page=8) and a [Bank of China Australia disclosure](https://pic.bankofchina.com/bocappd/australia/202502/P020250221407580567279.pdf#page=11). These are selected text comparisons with provisional labels. Cases share rules. This test cannot establish real conflict recall or institutional compliance.

The additional fields and instruction were tested together. Matching the frozen phrase and a continuous quotation is a proxy for extraction quality. Output ordering is provider-dependent. No conclusion about the model's internal reasoning follows.

[Per-case results](results.json) contain hashes and individual field checks. Recount with `python -m pytest -q benchmark/phase26v`. Full replay uses the original local archives in downloads and `python -m benchmark.phase26v.audit`. For new calls run `python -m benchmark.phase26v.run local` and `python -m benchmark.phase26v.run groq` with unused paths in the existing environment.

Next test a constraint on the decision itself. A gap requires affirmative evidence of incompatible terms for the same duty. Include paraphrased contradictions and different-party controls on fresh passages and measure lost true gaps alongside false alarms.
