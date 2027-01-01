# Phase 26T | Does the subject check transfer?

**Keep automatic clearance disabled.** The extra instruction corrected one Groq verdict on six public examples. It did not improve the number of public verdicts with both quotes verified. LFM3 returned gap on all ten questions with both prompts.

| Measure | LFM3 baseline | LFM3 check | Groq baseline | Groq check |
|---|---:|---:|---:|---:|
| Public verdicts correct | 0/6 | 0/6 | 4/6 | 5/6 |
| Public correct with both quotes | 0/6 | 0/6 | 4/6 | 4/6 |
| False gaps | 6 | 6 | 1 | 0 |
| Unsupported alignment | 0 | 0 | 1 | 1 |
| Fictional conflicts detected | 4/4 | 4/4 | 4/4 | 4/4 |
| Fictional correct with both quotes | 4/4 | 4/4 | 3/4 | 4/4 |

## Decision changes and failures

- Case 7 changed from gap to insufficient on Groq. A written acknowledgment listing a case number does not establish whether the receipt date is included. Both outputs corrupted a punctuation character, so neither passed strict quotation matching.
- Case 3 remained incorrectly aligned on Groq. A customer's option to escalate after 56 days without an answer does not prove a promise to respond within 56 days. The quoted fragment omitted the escalation context. This is the strongest reason to require actor and action evidence before clearing a comparison.
- Case 10 stayed a correctly detected fictional gap. The baseline cited the obligation to give reasons but missed the frozen deadline anchor. The revised quote included it. This illustrates a limitation of anchor scoring.
- No other verdict changed. No responses were invalid. LFM3 copied the reference anchors on every question while giving six false alarms per arm.

## Design and sources

The [protocol](PROTOCOL.md), [source excerpts and references](cases.json) and [runner](run.py) were committed before inference. The original 26S instruction, including its amount-specific language, was imported unchanged. Both arms shared new neutral wording for prose rather than dollar tables. Each model saw identical text and output settings, once per variant. The 40 responses represent ten paired questions. Rule inputs are author paraphrases. Quotes are checked against those inputs, not independently against legislation. All labels are provisional.

Canadian examples use [FCAC guidance](https://www.canada.ca/en/financial-consumer-agency/services/rights-responsibilities/rights-banking/make-complaint.html), [section 14 of the regulations](https://laws-lois.justice.gc.ca/eng/regulations/SOR-2021-181/FullText.html) and [Bank Act 627.43(4)](https://www.laws-lois.justice.gc.ca/eng/acts/B-1.01/page-67.html). The public excerpts are from [Innovation](https://www.innovationcu.ca/help/service-concerns.html), [Tangerine](https://www.tangerine.ca/en/legal/account-terms) and [Scotiabank](https://gtb.scotiabank.com/content/dam/scotiabank/canada/en/documents/icb.pdf#page=40). European examples use [GDPR Article 12(3)](https://eur-lex.europa.eu/eli/reg/2016/679/oj/eng), [Bank of Ireland](https://www.bankofireland.com/app/uploads/assets/Youth-Data-Privacy-Summary_Oct-25.pdf#page=11) and [AIB](https://www.aib.ie/dataprotection).

Cases 2, 5, 9 and 10 are fictional contradictions testing an unconditional extension, discretionary acknowledgment, a longer response period and refusal to explain a delay. All public cases are either aligned on the narrow question or insufficient. This sample cannot estimate recall for actual bank gaps. No claim about a bank's compliance, retrieval, PDF ingestion or production readiness follows.

[Per-case scores and hashes](results.json) can be recounted with `python -m pytest -q benchmark/phase26t`. Full replay uses the original local JSONL archives with `python -m benchmark.phase26t.audit`. Fresh calls use `python -m benchmark.phase26t.run local` and `python -m benchmark.phase26t.run groq` with unused output paths in the existing lab environment.

Next compare actor and action explicitly on fresh pairs with similar deadlines, including both matching and unrelated subjects. Keep one call per comparison.
