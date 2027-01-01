# Phase 27C | From digital PDFs to cited duty candidates

The local runner reads a digital PDF, generates page windows, calls the existing LFM3 runtime and exports candidate fields with page, character offsets and source digest. It is isolated from live review. It does not compare a policy to a regulation or clear a finding. Repeated actions can have conflicting interpretations. Keep the variants visible for review.

## Labelled trial

The [protocol](PROTOCOL.md) preceded selection. [Manual references](cases.json) were committed before inference. Six new synthetic PDFs and two bank excerpts rendered as digital PDFs contain eight annotated actions. The excerpts are from [ANZ](https://www.anz.co.nz/content/dam/anzconz/documents/common/ANZ-Electronic-Banking-Conditions.pdf#page=8) and [CommBank](https://www.commbank.com.au/support.credit-cards.unauthorised-card-use.html?ei=gsanb_faqs_1_unauth). Excerpt page numbers refer to generated PDFs. These examples are now development material. No independent legal review was performed.

| Candidate input | Windows | Source characters | LFM3 actions / complete | GPT-OSS actions / complete |
|---|---:|---:|---:|---:|
| Keyword filter | 8 | 458 | 2 / 0 | 5 / 3 |
| Every single-page window | 11 | 607 | 2 / 0 | 5 / 3 |
| Include adjacent pairs | 14 | 862 | 3 / 1 | 5 / 5 |

All counts are out of eight reference actions. A complete match requires at least one cited proposal matching all five reference anchors, including empty fields. It does not mean the whole document was interpreted correctly. A partial proposal from another window remains a risk. GPT-OSS recovered an exception and a trigger across page breaks. It also kept two incomplete proposals from the first pages. Neither model linked fields across the deliberately unrelated page pair. The local model still produced spurious proposals on that control.

GPT-OSS inferred an unstated actor for a direct instruction and changed wording while merging two separate actions. These two ungrounded proposals cost three actions. No alternative answers were substituted. In the adjacent arm, LFM3 generated 20 proposals, four rejected by the original substring check and twelve without a unique matching action anchor. GPT-OSS generated ten proposals, two rejected, eight grounded variants and six distinct action locations. Five reference actions were matched. Exact phrase scoring can reject valid paraphrases and can accept an overly broad field. [Per-document counts](results.json) retain duplicates and missed actions separately. Absent counters mean zero.

## Long-document diagnostic

The original 23-page ANZ PDF is separate from the labelled panel and overlaps one excerpt. It has no complete reference labels. The three-window cap selected page 3 under filtering and page 1 in both expanded arms. Of 144 available adjacent-arm candidates, 141 were skipped and no page pair was reached. GPT-OSS had no fully grounded proposals in those three adjacent-arm windows. This is a serious selection limitation. The Lloyds download was an error response and was excluded before inference.

## Execution and limits

Each main model processed 20 unique requests including six for ANZ. Reuse across arms prevents resampling. Both used the same strict fields, temperature zero, seed 26 and 1,024 completion tokens. Local reasoning was off. Groq openai/gpt-oss-120b used low reasoning. The optional Gemini Hydrogen model metadata request succeeded, but the first synthetic request returned 503 and one retry timed out. No three-way comparison is reported.

The benchmark used the original frozen substring verifier. A post-run local smoke test found that a substring could match part of a longer word. Standalone export now checks whole-word boundaries against the page and flags its output as unreviewed. Scoring is unchanged.

## Run locally

Use the existing Phase 24 Python environment and local Phase 26 model installation. Supply a new output filename. Local extraction uses temporary model logs and makes no hosted calls. A three-window preview is the default. Full mode can be slow and can return duplicate or inconsistent candidates.

    python -m benchmark.phase27c.pipeline input.pdf output.json --all-windows

For benchmark replay place the pinned ANZ source at downloads/anz.pdf. The archived responses remain in the original worktree. Run python -m benchmark.phase27c.audit local groq there. Independent runs in a fresh worktree use python -m benchmark.phase27c.run local or python -m benchmark.phase27c.run groq. The latter sends the pinned evaluation text only.

Next test a document-wide selection strategy under a fixed budget and reconcile overlapping duty variants. Reserve fresh, independently annotated full documents before making an adoption decision.
