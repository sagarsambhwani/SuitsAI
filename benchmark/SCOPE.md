# Evidence isolation · first vertical slice

Run `python -m benchmark.scoped_pairs` from the repository root with the same PDFs and models as the [first run](FIRST_RUN.md). The source pages and term checks are unchanged. The new probe selects one row or clause on each regulation page instead of a cross-row window. It does not supply a target page to policy search. The original benchmark remains separate. This is a recheck on known examples, not an independent estimate of accuracy.

| Regulation | Bank | What happened |
| --- | --- | --- |
| Failed ATM withdrawal | Union | The first suggestion on p. 14 contained the debit and cash-not-dispensed triggers, T+5 and INR 100 per day. Qwen abstained. |
| Failed ATM withdrawal | IndusInd | The first suggestion on p. 14 retained the same observations without the adjacent merchant row. Qwen abstained. |
| Provisional credit | Union | The first suggestion on p. 22 refers to earlier conditions. The workflow stopped before inference. |
| Provisional credit | IndusInd | No matching candidate. No model call. The absence of a match does not prove a gap. |

[Machine-readable results](scoped-pairs.jsonl) · All four comparisons remain unresolved. The checker cannot accept insufficient evidence.

This local prototype recognizes selected event terms and numbered paragraph and table boundaries. Its labels are not an exhaustive ontology. It can miss synonyms, exclusions, continuation pages and multi-column layouts. Automatic suggestions omit spans longer than 1,400 characters. Manual selection remains possible. A number can occur in different conditions within the same event.

Next, resolve referenced conditions and distinguish different actions and deadlines inside a clause. Evaluate on unseen document layouts before making release claims.

[Suite summary](scope-suite.txt) · 60 passed, 7 legacy failures. Local model smoke test passed. The 20-hour policy triggered review against the 12-hour example, and the analyst could not accept the finding.
