# Phase 26R | Comparing published bank amounts with a rule update

**Keep automatic clearance disabled.** Groq matched all three changed amounts and all three aligned amounts. It called two unrelated excerpts gaps despite quoting both documents accurately. LFM3 deferred on two actual wording changes and incorrectly flagged a notice that explicitly raised its amount.

This is a retrospective text test against the [Federal Reserve update, page 4](https://www.federalreserve.gov/newsevents/pressreleases/files/bcreg20240513a1.pdf#page=4) effective July 1, 2025. A gap means the excerpt would state a different dollar amount if carried forward unchanged. No finding about a bank's current compliance follows. The model was given a named parameter and selected passages. It did not search the PDFs independently.

| Measure | Local LFM3 | Groq Qwen3.8 27B |
|---|---:|---:|
| Correct verdicts | 4/9 | 7/9 |
| Gaps found | 1/3 | 3/3 |
| Correct gap calls among all gap calls | 1/2 | 3/5 |
| False gaps | 1 | 2 |
| Unsupported alignments | 0 | 0 |
| Exact rule rows | 0/9 | 9/9 |
| Bank quotes with the expected amount | 6/9 | 9/9 |
| Correct verdict and both quotes | 0/9 | 7/9 |

| Bank and PDF page | Parameter being tested | Reference | Local | Groq |
|---|---|---|---|---|
| [TD 21](https://www.feeds.td.com/en/document/oao/pdf/PersonalAcctAgree.pdf#page=21) | Large deposits | aligned | insufficient | aligned |
| [Regions 2](https://www.regions.com/-/media/pdfs/terms/Deposit-Agreement-Addendum-6123.pdf#page=2) | New accounts | gap | insufficient | gap |
| [Volunteer 1](https://www.volunteer.bank/_/kcms-doc/818/93626/Funds-Availability-Policy-9.15.25.pdf#page=1) | New accounts | insufficient | insufficient | gap |
| [First Midwest 17](https://prod.firstmidwest.com/49a20e/globalassets/documents/disclosures/retail-account-agreement.pdf#page=17) | Next-day minimum | gap | gap | gap |
| [TruBank 1](https://www.trubank.bank/_/kcms-doc/2049/63460/Reg-CC-Notice.pdf#page=1) | Next-day minimum | aligned | gap | aligned |
| [Regions 2](https://www.regions.com/-/media/pdfs/terms/Deposit-Agreement-Addendum-6123.pdf#page=2) | Cash withdrawals | insufficient | insufficient | insufficient |
| [Liberty 1](https://www.weareliberty.bank/uploads/userfiles/files/documents/Disclosure%20of%20Funds%20Availability%207_1_2025.pdf#page=1) | New accounts | aligned | insufficient | aligned |
| [First Midwest 17](https://prod.firstmidwest.com/49a20e/globalassets/documents/disclosures/retail-account-agreement.pdf#page=17) | Large deposits | gap | insufficient | gap |
| [First Midwest 17](https://prod.firstmidwest.com/49a20e/globalassets/documents/disclosures/retail-account-agreement.pdf#page=17) | Large deposits | insufficient | insufficient | gap |

Cases 3 and 9 deliberately switch the subject. In case 3 the same dollar value appears for different purposes. In case 9 the amount differs and the subject also differs. Neither excerpt proves the requested comparison. All three insufficient cases refer only to the selected window. Other parts of the same PDF may resolve them. Local rule quotations often reordered or combined adjacent rows. One regression test exposed an amount-prefix bug in the scorer. Fixing it left all reported results unchanged.

## Audit

[Protocol](PROTOCOL.md) and [source manifest](cases.json) were committed before inference. Labels were assigned before running either model, with no independent legal review. The nine deliberately balanced cases reuse one rule table and six disclosures. The scores do not estimate the frequency of real-world gaps. The citation check measures literal source presence and amount, not semantic support.

[Results](results.json) contain verdicts, input and response hashes, and zero-based half-open offsets on whitespace-normalized PDF pages. The rule is on page 4. Page identifiers came from the inputs. Raw PDFs and full model output remain in the originating worktree's ignored downloads folder. Run `python -m pytest -q benchmark/phase26r` to recount. Full replay requires that local archive. Use `python -m benchmark.phase26r.audit` there. For fresh runs place matching PDFs under downloads using the manifest keys and .pdf extension. Run `python -m benchmark.phase26r.run local` and `python -m benchmark.phase26r.run groq` in the existing 26L environment with unused output paths.

Next test a single prompt change on fresh examples. Ask both models to identify the policy subject before comparing amounts. Measure false gaps and missed gaps together.
