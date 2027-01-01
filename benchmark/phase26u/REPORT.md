# Phase 26U | Who acts, and what do they do?

**Keep the extra instruction experimental.** Groq corrected one fictional role reversal. The primary failure persisted. Both prompts treated a customer's ability to escalate as proof of a bank response commitment. LFM3 called every comparison a gap.

| Metric | Local prior | Local added instruction | Groq prior | Groq added instruction |
|---|---:|---:|---:|---:|
| Correct public verdicts | 0/4 | 0/4 | 3/4 | 3/4 |
| Correct fictional verdicts | 3/6 | 3/6 | 4/6 | 5/6 |
| Correct verdicts with verified spans | 3/10 | 3/10 | 7/10 | 8/10 |
| Unsupported matches on insufficient excerpts | 0/4 | 0/4 | 1/4 | 1/4 |
| False gaps | 7 | 7 | 2 | 1 |
| Missed conflicts | 0/3 | 0/3 | 0/3 | 0/3 |
| Insufficient verdicts | 0 | 0 | 1 | 2 |

All 40 answers were valid. All three contradictions were fictional. The local model's zero missed conflicts came with seven false alarms on each arm. Zero false matches under those conditions is uninformative.

## Inspecting the decisions

- **1, public**. The [Chase excerpt](https://www.chase.co.uk/gb/en/support/making-a-complaint/) addresses referring a complaint to an ombudsman after a wait. Both Groq quotes omitted the ombudsman action. Neither established the firm's duty to send a response. Both verdicts were aligned.
- **4, fictional**. A bank promising to acknowledge a closure request within seven working days leaves the actual closure deadline unknown. Both Groq verdicts were gap despite both quotes passing. Silence about completion cannot establish a contradiction.
- **8, fictional**. The customer owed a reply to the firm. Groq changed from gap to insufficient. This was the only verdict switch on either model.

## Scope and reproduction

The other public excerpts come from [Starling](https://www.starlingbank.com/how-to-complain/), [Axis](https://cug.axisbank.com/docs/default-source/default-document-library/customer-compensation-policy.pdf#page=16) and [SBI Card](https://www.sbicard.com/sbi-card-en/assets/docs/pdf/who-we-are/notices/policy-for-the-issuance-and-conduct-of-credit-cards-2023.pdf#page=6). Rule summaries are based on [FCA DISP 1.6](https://handbook.fca.org.uk/handbook/disp1/disp1s6) and [RBI paragraph 19](https://rbi.org.in/notifications/reserve-bank-india-commercial-banks-credit-cards-and-debit-cards-issuance-and-conduct-directions-2025-updated-october-1-2026-13155). They are author paraphrases. The test assumes a narrow textual comparison, including the ordinary UK response period and the Indian closure timeline after dues are paid. It cannot establish institutional applicability, performance on full policies or legal compliance. Selected passages may omit relevant statements elsewhere.

[Protocol](PROTOCOL.md), [cases](cases.json) and [prompts](run.py) were committed before inference. Both arms used the Phase 26T subject check including its amount language. The candidate added a single instruction and retained the same response schema. Only outcomes are observable. The provisional labels and evidence anchors are not independently adjudicated.

[Per-question results](results.json) include input and output hashes. Recount with `python -m pytest -q benchmark/phase26u`. Full verification uses local JSONL files in downloads and `python -m benchmark.phase26u.audit`. For fresh inference with unused output paths run `python -m benchmark.phase26u.run local` and `python -m benchmark.phase26u.run groq`.

Next test a single-call answer that cites the responsible party and the operative action from each side. Require evidence of an incompatible commitment before reporting a gap. Score new false alarms, unsupported matches and loss of correct decisions on fresh passages.
