# Phase 26N | Classifying a named action

Groq Qwen3.8 27B matched all 12 provisional labels and local LFM3 1.7B matched eight. We supplied the target action in every question. This measures classification after someone identifies a candidate, leaving autonomous discovery untested.

| Measure | Local | Groq |
|---|---:|---:|
| Required | 2/4 | 4/4 |
| Permitted | 4/4 | 4/4 |
| Unclear | 2/4 | 4/4 |
| Unsupported required calls | 1/8 | 0/8 |
| Both questions correct on repeated passages | 1/4 | 4/4 |
| Invalid responses | 0 | 0 |

## Review the errors

- [1026.25](https://www.law.cornell.edu/cfr/text/12/1026.25) and [1026.23](https://www.law.cornell.edu/cfr/text/12/1026.23) produced two missed duties locally. Allowing an inspection was mandatory for the creditor. The notice duty remained even though new material disclosures were unnecessary.
- [1024.39](https://www.law.cornell.edu/cfr/text/12/1024.39) produced a false duty locally. Informing a borrower about options does not establish that the servicer must approve one.
- [1005.14](https://www.law.cornell.edu/cfr/text/12/1005.14) produced a false permission locally. The question reversed the condition about whether an error occurred.

These are readings of the selected sentences only. Other sources were [1026.10](https://www.law.cornell.edu/cfr/text/12/1026.10), [1024.41](https://www.law.cornell.edu/cfr/text/12/1024.41), [1002.5](https://www.law.cornell.edu/cfr/text/12/1002.5) and [1026.9](https://www.law.cornell.edu/cfr/text/12/1026.9).

## Limits and reproduction

Eight short US regulatory excerpts, four repeated with another question. The author wrote the targets and provisional labels before inference. Wording can cue the answer. Unclear here means insufficient textual support. Prohibitions, unseen RBI documents, retrieval and full policy comparison remain untested. The task differs from 26M so these scores do not measure improvement in extraction.

[Protocol](PROTOCOL.md) and [references](cases.json) were frozen before testing. Both providers received identical prompts and a one-label schema. A setup attempt produced one local response with the old six-field schema and stopped on a logging error. It was excluded before scoring. The corrected run used the same inputs from the beginning. No production changes.

Recount [local](26n-local.jsonl) and [Groq](26n-groq.jsonl) responses with `python -m benchmark.phase26n.run`. Add `local` or `groq` for new calls with the 26L environment and unused output paths.

Next give both models fresh passages without target hints. Ask for each action and its label. Count omitted duties and invented obligations separately.
