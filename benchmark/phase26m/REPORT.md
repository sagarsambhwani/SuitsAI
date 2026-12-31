# 26M | Direct extraction from eight public banking passages

**Keep review manual.** Groq matched all six fields on one of five duties and left one of three permissions empty. LFM3 matched no complete cases. Each model received all eight inputs. Both returned valid JSON throughout.

| Model | Exact duties | Correctly empty permissions | Exact present fields | Spurious fields |
|---|---:|---:|---:|---:|
| LFM3 1.7B | 0/5 | 0/3 | 10/21 | 27/27 |
| Groq Qwen3.8 27B | 1/5 | 1/3 | 15/21 | 4/27 |

## Source and review

| Title 12 source | Groq result |
|---|---|
| [1005.11](https://www.law.cornell.edu/cfr/text/12/1005.11) | Exact duty |
| [1024.33](https://www.law.cornell.edu/cfr/text/12/1024.33) | Merged trigger with deadline |
| [1005.10](https://www.law.cornell.edu/cfr/text/12/1005.10) | Extracted a confirmation action and deadline from a permission |
| [1002.9](https://www.law.cornell.edu/cfr/text/12/1002.9) | Omitted the document as grammatical actor |
| [1024.36](https://www.law.cornell.edu/cfr/text/12/1024.36) | Included event deadline in action |
| [1002.12](https://www.law.cornell.edu/cfr/text/12/1002.12) | Put retention end in deadline |
| [1026.12](https://www.law.cornell.edu/cfr/text/12/1026.12) | Correctly empty |
| [1005.9](https://www.law.cornell.edu/cfr/text/12/1005.9) | Extracted an optional omission as an action |

The clearest risk is treating optional language as a required action. The model left the mandatory verb empty in those examples, so these are spurious extracted fields, not final compliance findings. Several other misses preserved the relevant words in a different field. The provisional choice of a document as actor is debatable. Exact match measures formatting and interpretation together.

[Protocol](PROTOCOL.md) and [labels](cases.json) were frozen before inference. Each model used the [26L prompt](../phase26l/task.py) and [scoring](../phase26l/audit.py). See [local](26m-local.jsonl) and [hosted](26m-groq.jsonl) replies. Recount with `python -m benchmark.phase26m.run` from the checkout root. Add `local` or `groq` for fresh inference in a checkout with unused output paths and the corresponding 26L environment.

This small, deliberately mixed sample has no independent review. Prior project searches checked opening text only. These are sentences outside their full context. They do not measure PDF ingestion, RBI applicability or end-to-end decisions. Next isolate one question on fresh examples. Can each model distinguish required, permitted and unclear actions before filling fields?
