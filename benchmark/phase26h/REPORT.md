# Phase 26H · Lending and collections

**The app's default Qwen2.5 1.5B returned unknown on all 14 first choices.** It missed both deliberately changed deadlines and one provisional conflict in an original document. The review logic returned insufficient in all 14 cases. Automatic review remains unsuitable.

[Protocol](PROTOCOL.md) · [Five policy URLs and hashes](sources.json) · [Reference rows](cases.json) · [Inputs and answers](responses.jsonl) · [Recount](results.json)

## Findings

| Question | Observation |
|---|---|
| Could search produce a reference window? | 7 of 10 cases with expected evidence |
| Did it rank in the top three? | 6 of 10, all first |
| Did the model agree on the six strict hits? | 1 of 6, the ambiguous contact-hour case |
| Were deliberate gaps in evidence respected? | 4 of 4 abstentions |
| Were alignments recognized? | 0 of 6 |
| Were conflicts recognized? | 0 of 3, including 0 of 2 synthetic changes |
| Did giving the missed RBL reference directly help? | No. The additional diagnostic returned unknown |

The five matching verdicts out of 14 equal an always-unknown baseline. No affirmative decisions were made. This cannot establish safe clearance or detection accuracy. References are provisional, created before search using a second PDF reader. Cases are correlated. There are ten original questions and four controlled variants, five policy PDFs and one previously used RBI document. The study concerns textual differences only. It does not decide legal applicability or any bank's current compliance.

## What failed

- **Cases 1 and 9, IDFC FIRST.** The original and altered first windows contain the complete transfer rule. In the synthetic case, the explanation mentions the 21-day versus 30-day discrepancy and the answer remains unknown. Case 10 also mentions both numbers. The source files were never edited.
- **Cases 2 and 10, J&K Bank.** The first suggestion starts after the transfer trigger. The page extraction also breaks a word inside the frozen phrase. The deadline alone cannot establish applicability. Both misses are retained.
- **Case 4, IDFC FIRST.** The first passage contains the nondiscrimination clause and exception. Spaces inside a word and around a hyphen prevent the required exact phrase match. This is a scoring limitation. The answer remains unknown.
- **Case 7, RBL.** The first three suggestions come from page 4 about contact hours. The reference on page 9 covers calls and a late-call exception. The extra comparison used the earliest complete matching window, without replacing the first answer. Both outputs abstained.
- **Case 8, IndusInd.** The policy discusses contact and qualifications. The rule concerns calls and excludes microfinance. The provisional label preserves that ambiguity.
- **Cases 11–14.** Two copies with page 3 omitted and two unrelated questions still produced suggestions. Abstention happened equally often with complete evidence.

The test used the unchanged default prompt on every first result to observe raw reasoning even if the normal scope gate would have bypassed the model. The existing workflow evaluation was replayed separately. Eight first results were deferred at the scope check and six at the qualification check. Guard behavior is a separate bottleneck. The app, thresholds and review decisions are unchanged.

## Next test

Keep these cases as regressions. Use new topics with paired controls that change a single condition while preserving the rest of the source. Independently verify the clause boundaries, exceptions and alternative quotations. Compare models on the same complete inputs before adjusting the safety checks. Measure whether the verdict changes on a contradiction, stays stable on harmless rewording and abstains when the triggering condition is removed.

## Reproduction

Use the [Phase 26F master PDF](../phase26f/sources.json) and five matching PDFs named by key in downloads. The archived recount requires no model. The second command reconstructs the rule, policy variants, windows, rankings and guard results from sources. The third produces a private offline viewer. Keep generated documents and views local.

```sh
python -m benchmark.phase26h.audit
python -m benchmark.phase26h.audit downloads ../VoyagerAI-phase26f/downloads/master.pdf
python -m benchmark.phase26h.viewer downloads ../VoyagerAI-phase26f/downloads/master.pdf downloads/compare.html
python -m pytest -q benchmark/phase26h
```

A separate live replication can run with the existing local model and REVIEW_PORT via `python -m benchmark.phase26h.run downloads ../VoyagerAI-phase26f/downloads/master.pdf downloads/new.jsonl`. The recorder refuses to overwrite an archive.

The full Phase 26 suites passed 127 tests with the existing asyncio_mode configuration warning. The PDF parser logged invalid object pointers during extraction. All pages produced text, which does not prove fidelity. Before any model calls, a preflight rejected a synthetic file containing mixed page identities. The runner now gives each variant its own document identity. No labels or prompts were changed.
