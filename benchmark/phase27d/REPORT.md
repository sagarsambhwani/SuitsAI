# Phase 27D | Whole-document duty extraction

**Decision** Use full coverage for candidate discovery. Do not accept a candidate as a resolved duty solely because every page was processed.

The [protocol](PROTOCOL.md) and selector were frozen before the [panel](cases.json). The short preview uses the first three windows of each full run, so no request was regenerated to improve a score. LFM3 and Groq GPT-OSS 120B each processed 30 distinct inputs with the Phase 27C prompt and a 1,024-token completion budget. The local runtime disables reasoning and Groq uses low effort. The optional Gemini Hydrogen run covered three inputs on the first control. No invalid model responses were observed. Empty answers and rejected citations are counted separately.

## Three new synthetic PDFs

Seven manually labelled actions across ten pages. Each action requires a grounded phrase on the correct page. A complete match requires the actor, action, deadline, condition and exception anchors, including empty fields where applicable. A site has competing readings if distinct field citations share an action location or if action spans overlap. This conservative flag includes wording differences such as a modal verb. It does not necessarily indicate a semantic conflict.

| Measure | LFM3 preview | LFM3 full | GPT-OSS preview | GPT-OSS full |
|---|---:|---:|---:|---:|
| Windows | 9 | 17 | 9 | 17 |
| Pages fully covered | 8 | 10 | 8 | 10 |
| Actions found | 3 | 4 | 5 | 7 |
| Missed actions | 4 | 3 | 2 | 0 |
| Complete in at least one reading | 0 | 1 | 2 | 3 |
| Complete without competing readings | 0 | 0 | 1 | 1 |
| Rejected proposals | 3 | 9 | 0 | 2 |
| Exact duplicate proposals removed | 0 | 3 | 0 | 4 |
| Flagged action locations | 1 | 8 | 1 | 5 |
| Locations unmatched to a label | 5 | 9 | 0 | 0 |

The full run added eight model inputs for the controls. On the first control, GPT-OSS and Gemini both preserved the exception in the paired window but omitted it in the first page alone. LFM3 had no complete reading. All three retained competing variants. This single case cannot rank Gemini against either model.

The second control exposed ambiguity when the same actor appears on both pages. The citation verifier rejects a field without a unique location. The third control repeats the same action on two different pages. GPT-OSS preserved both occurrences but put the triggering events inside the deadlines. Exact evidence did not guarantee correct field assignment.

## Public PDF diagnostic

The [Ally consumer privacy notice](https://www.ally.com/content/dam/pdf/corporate/ally.privacy-notice.2014-01-01.v1.pdf) is a two-page digital PDF. The preview left 3,657 non-whitespace characters outside windows that received valid responses. Both full runs processed all 13 distinct windows, covering both extracted pages with zero unseen non-whitespace characters. LFM3 retained 14 action locations and rejected 35 proposals. GPT-OSS retained one location and rejected nine proposals. The notice has no independently verified list of duties. These numbers measure processing and disagreement, not accuracy. Missing text in PDF parsing is outside the coverage denominator.

The older 23-page ANZ file was used only to verify that planning schedules all 144 windows, including 22 adjacent pairs. No new model run on ANZ was included. The panel is development material going forward.

## Local use and replay

From the repository root in the Phase 24 environment with the existing local runtime and weights:

    python -m benchmark.phase27d.document input.pdf new-output.json

The local command submits all distinct windows to the local model. The output contains page-relative citation offsets, a source hash, incomplete coverage, discarded proposal counts, shared evidence and alternative readings. Overlap indices refer to the zero-based sites list. Identical readings are collapsed and all distinct supporting window IDs remain. It does not infer scope or issue compliance decisions. Only readable digital PDFs within existing ingestion limits are supported. The command refuses to overwrite an existing output.

For reproduction place the hash-pinned public file at downloads/ally.pdf. On a fresh worktree run python -m benchmark.phase27d.run with local, groq or gemini as the argument. Hosted runs use only the fixed panel. Replay saved inputs with python -m benchmark.phase27d.audit and run python -m pytest -q benchmark/phase27d. [Results by document](results.json) exclude private archives.

The next test should check whether competing readings really disagree, using independent labels for exception attachment and repeated actors. Keep both source locations and require independent evidence before suppressing any variant.
