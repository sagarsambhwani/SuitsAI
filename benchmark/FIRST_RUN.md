# Release blocked

First observations on the phase 6 implementation. Tests and measurement tools are phase 7 deliverables, irrespective of the candidate's score.

- Frozen controls: 4 true positives and 2 true negatives at the contradiction check. All five page anchors found in retrieval windows. Windows can contain adjacent rows. This does not demonstrate structured table reconstruction.
- Independent numeric check: 5 true positives, 4 true negatives, 3 false negatives and no false positives. The binary guard cannot abstain. The first two held-out cases paraphrase [RBI timing provisions](https://rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=13140). The other ten are synthetic. See holdout-result.json. Once evaluated these become regression cases.
- Live pairs: all four reached Qwen 2.5 1.5B and Nomic Embed Text via local Ollama. Four abstentions. Three top passages contained the expected terms. The fourth lacks a validated reference answer. The search covered each whole policy with a chosen source window. These are clause-level probes, not full-document verdicts. No bank compliance rating can be derived.
- 47 passed, 7 failed across checks and original tests. Two requests omit required dates, three paths need Neo4j and two need AWS. No skipped failures. Earlier integrations still require those dependencies.

To reproduce, use a disposable database and local storage, provision the PDF files in README.md, start local Ollama with both models, and run python -m benchmark.release. The check exits nonzero on missing evidence, unresolved comparisons or failed tests. It never merges branches.

## Recheck after bounds revision

The minimum-period, deadline phrasing and repeated-unit changes improved the original 9/12 to 12/12 on the same cases. See [regression-result.json](regression-result.json). This is a regression measurement after seeing the errors. It is not a fresh accuracy estimate.

The second full four-pair run produced byte-identical JSON to [first-pairs.jsonl](first-pairs.jsonl). All four still lack a supported judgment. The latest suite had 54 passing tests and the same seven failures. The local review API smoke test caught a 20-hour versus 12-hour conflict with an unknown model opinion and enforced a second review role. Release remains blocked.
