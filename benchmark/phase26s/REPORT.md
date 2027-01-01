# Phase 26S | Check the subject before comparing amounts

Groq corrected four decisions on ten questions without losing a correct answer. LFM3 deferred on every question under both prompts. Retain the subject check for further evaluation. Production remains unchanged.

| Measure | LFM3 baseline | LFM3 check | Groq baseline | Groq check |
|---|---:|---:|---:|---:|
| Correct verdicts | 4 | 4 | 6 | 10 |
| Correct with both quotes verified | 0 | 0 | 6 | 10 |
| Gaps found out of three | 0 | 0 | 3 | 3 |
| False gaps | 0 | 0 | 2 | 0 |
| Unsupported alignments | 0 | 0 | 2 | 0 |
| Insufficient verdicts | 10 | 10 | 0 | 4 |
| Verified rule / policy quotes | 0 / 6 | 0 / 6 | 10 / 10 | 10 / 10 |
| Invalid responses | 0 | 0 | 0 | 0 |

## Which decisions changed?

Each row below is one passage tested twice. The first question asked about the actual subject and the second asked about the other threshold. Groq kept all four correct same-subject results. Only the second question changed.

| Public bank disclosure | Actual subject | Groq on actual subject | Groq on other subject, before | After |
|---|---|---|---|---|
| [Heritage p. 2](https://www.ourheritage.bank/hubfs/Website%20Disclosures%20and%20Disclaimers/Funds%20Availability%20Notice%20update%207.20.2022.pdf#page=2) | Large deposit | Gap | Gap | Insufficient |
| [Essex p. 1](https://www.essex.bank/application/files/9917/5927/8286/essex-bank-ability-to-withdraw-funds.pdf#page=1) | New account | Aligned | Aligned | Insufficient |
| [NewBank p. 8](https://www.newbankusa.com/wp-content/uploads/2023/10/DEPOSIT-ACCOUNT-DISCLOSURE-STATEMENT-AND-AGREEMENT-Oct2023.pdf#page=8) | New account | Gap | Gap | Insufficient |
| [Alliance p. 1](https://www.alliancebank.us/assets/files/2025/06/reg-cc-disclosure.pdf#page=1) | Large deposit | Aligned | Aligned | Insufficient |

The other two questions compared the initial next-day amount. Both Groq variants flagged NewBank's older amount and matched Alliance's revised amount. Groq quoted the correct table rows and bank amounts throughout. The [Federal Reserve table, page 4](https://www.federalreserve.gov/newsevents/pressreleases/files/bcreg20240513a1.pdf#page=4) lists the same dollar threshold for large deposits and new accounts. The original answers tracked dollar equality even when the policy concerned the other subject. The added instruction required the model to identify the event before comparing amounts. Same call count per comparison.

## Limits and replay

These are six selected windows from four fresh disclosures, one previously used rule table and ten correlated questions with provisional labels. A gap applies to historical wording if carried forward to July 1, 2025. This cannot establish a bank's current compliance, full-document retrieval or general accuracy. LFM3's four correct deferrals came with zero decisive answers. The Groq improvement merits an unchanged subject check on fresh non-dollar cases before rollout.

[Protocol](PROTOCOL.md) and [sources](cases.json) were frozen before inference. [Results](results.json) include individual verdicts, normalized PDF offsets and request and response hashes. Run `python -m pytest -q benchmark/phase26s` to recount. Full replay requires the five original PDFs and both JSONL archives under downloads in this worktree. Raw files stay local. Use `python -m benchmark.phase26s.audit` to rescore. For fresh calls use `python -m benchmark.phase26s.run local` and `python -m benchmark.phase26s.run groq` with the matching PDFs and unused output paths.
