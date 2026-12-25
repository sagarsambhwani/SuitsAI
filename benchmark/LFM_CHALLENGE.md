# LFM3 1.7B • ATM challenge

The eight cases and labels were committed before inference in ddd93ff. This is a small development probe using known RBI and bank excerpts with synthetic mutations. It tests comparison after passage selection. It does not measure document retrieval or judge either bank.

| Case | Expected model label | LFM3 | Workflow |
| --- | --- | --- | --- |
| Union unchanged | consistent | consistent | matching bounds |
| IndusInd unchanged | consistent | unknown | insufficient |
| Reversal and penalty start delayed to T+7 | conflict | unknown | possible gap |
| Daily amount reduced to INR 50 | conflict | consistent | possible gap |
| Written claim within 24 hours added | conflict | unknown | insufficient |
| Micro-ATMs excluded | conflict | conflict¹ | insufficient |
| POS instead of ATM | unknown | unknown¹ | insufficient |
| Matching ATM plus lower unrelated POS amount | unknown | conflict¹ | insufficient |

¹ The workflow stopped before inference. A standalone diagnostic used the same two passages and prompt once. It did not affect the stored finding.

- LFM3 labelled 1 of 4 violations as conflict, abstained twice and incorrectly labelled one consistent. It raised no conflict on either unchanged control. It incorrectly raised a conflict on the mixed-event input. Three of eight labels matched, including one expected abstention.
- VoyagerAI flagged both numerical changes through independent checks. Both added restrictions remained unresolved. No violation received a matching-bounds finding. The two transaction traps were held for review.
- The explanations identified all four planted changes. Only the Micro-ATM exclusion had the correct conflict label. The written-claim answer also described compensation as charged to the account holder. The mixed case wrongly used POS evidence to judge an ATM obligation. Some reasons end mid-sentence despite normal generation stops. The existing schema caps reasons at 500 characters.
- All eight calls completed. No retries, cloud calls, prompt changes, threshold changes or production edits.

Run with the four files specified in evidence/README.md and the pinned local Ollama model. Set REVIEW_PORT for the local server and run `python -m benchmark.lfm_challenge`. Output budget 8192, context 12288, temperature zero. [Recorded responses](lfm-challenge.jsonl) include diagnostic outputs and timings. The budget is trial-only. Release remains blocked.
