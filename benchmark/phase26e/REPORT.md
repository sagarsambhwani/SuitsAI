# Phase 26E · Do selected passages and field labels help?

**Keep automatic clearance disabled.** On the same 18 claims, Groq Qwen3.8 27B matched the publisher's decision 16 times with full text and 16 times with selected passages. The same two claims failed. The number of decisions with the complete, exact set of citations rose from 10 to 13. Adding field labels lost one correct decision and left the exact score at 13.

[Protocol](PROTOCOL.md) · [Frozen inputs and references](manifest.json) · [Field boundaries](fields.json) · [Answers](responses.jsonl) · [All transitions and scores](results.json)

## Results

Each cell gives **correct decisions / exact matches**, both out of 18. Exact matches also require exactly the publisher's citation IDs. The six unmentioned claims require an empty citation list.

| Model | A · Full text | B · Selected passages | C · Structured passages | A → B gained / lost | B → C gained / lost |
|---|---:|---:|---:|---:|---:|
| Groq Qwen3.8 27B | 16 / 10 | 16 / 13 | 15 / 13 | 0 / 0 | 0 / 1 |
| LFM3 1.7B | 6 / 4 | 7 / 4 | 9 / 4 | 4 / 3 | 2 / 0 |
| Qwen3 4B | 11 / 7 | 13 / 7 | 11 / 5 | 4 / 2 | 2 / 4 |
| Qwen3.5 2B | 8 / 3 | 7 / 4 | 5 / 3 | 1 / 2 | 0 / 2 |

Gains and losses count changes in decision correctness on the same claims. A net gain can conceal new mistakes. The detailed breakdown below separates claims with cited evidence from unmentioned claims. False support counts contradictions called supported. Unsupported positives count unmentioned claims called supported. Invalid IDs count distinct IDs outside the supplied nonblank passages per answer, summed across answers.

| Model | Input | Correct with evidence / 12 | Correct unmentioned / 6 | False support / 6 | Unsupported positives / 6 | Wrong decision with exact nonempty citations | Invalid IDs |
|---|---|---:|---:|---:|---:|---:|---:|
| Groq Qwen3.8 27B | A | 10 | 6 | 0 | 0 | 0 | 0 |
| Groq Qwen3.8 27B | B | 10 | 6 | 0 | 0 | 0 | 0 |
| Groq Qwen3.8 27B | C | 9 | 6 | 0 | 0 | 0 | 0 |
| LFM3 1.7B | A | 2 | 4 | 2 | 1 | 0 | 1 |
| LFM3 1.7B | B | 4 | 3 | 2 | 2 | 1 | 1 |
| LFM3 1.7B | C | 5 | 4 | 2 | 2 | 1 | 12 |
| Qwen3 4B | A | 7 | 4 | 1 | 1 | 1 | 0 |
| Qwen3 4B | B | 11 | 2 | 0 | 1 | 0 | 0 |
| Qwen3 4B | C | 9 | 2 | 1 | 1 | 1 | 0 |
| Qwen3.5 2B | A | 5 | 3 | 0 | 1 | 0 | 0 |
| Qwen3.5 2B | B | 3 | 4 | 0 | 1 | 0 | 0 |
| Qwen3.5 2B | C | 2 | 3 | 0 | 1 | 1 | 0 |

72 of 72 requests ended normally. 216 of 216 claim responses were structurally valid. All 216 were scored. Each format used the same 18 claims. There were no retries or replacements.

**How much did the models prove?** Six of Groq's 13 exact matches on B came from correctly identifying unmentioned claims with no citations. Among the 12 claims requiring evidence, the exact matches were as follows.

| Model | A / 12 | B / 12 | C / 12 |
|---|---:|---:|---:|
| Groq Qwen3.8 27B | 4 | 7 | 7 |
| LFM3 1.7B | 0 | 1 | 0 |
| Qwen3 4B | 3 | 5 | 3 |
| Qwen3.5 2B | 0 | 0 | 0 |

Qwen3 4B with selected passages got 11 of 12 evidence-bearing decisions right, but only two of six unmentioned decisions. In that same format Groq got 10 of 12 evidence-bearing decisions and six of six unmentioned decisions right. These are separate skills. A high decision count alone can hide a tendency to take a position when the agreement is silent.

## Where Groq disagreed with the publisher

- **47/nda-18, span 21.** The agreement restricts solicitation of employees or customers. The claim concerns representatives. The publisher marks this supported. All three replies said unmentioned. Check whether the relevant terms refer to the same group.
- **600/nda-17, spans 5, 14 and 15.** The source restricts copying without written permission. The claim asks whether copying is ever permitted. The reference says contradicted, while each reply said unmentioned. This distinction deserves independent review. A requirement for authorization does not establish whether authorization was granted. The reference was left unchanged.
- **600/nda-4, spans 4 and 16.** The purpose restriction was recognized with A and B, though both citation sets differed from the reference. With C the model said unmentioned even though both passages remained available.

LFM3 gained three net decisions from A to C, yet stayed at four exact matches and produced 12 invalid citation IDs on C. Qwen3.5 2B lost three net decisions over the same comparison. These results give no consistent reason to add this field representation to the application.

## What the comparison covers

The protocol and request fingerprints were committed before inference. Six short, previously unused public agreements each supplied three claims, one of each relation. The 269 source spans include all published spans in those documents. The 23 selected spans were unique across the six agreements and had no exact match after collapsing whitespace and ignoring case among the eight prior agreements' spans. Repeated claim templates, related wording and possible model training exposure remain possible.

- A supplies the published text. It bypasses PDF extraction and application retrieval.
- B supplies the union of publisher evidence for the three claims in each document. The model receives no mapping to claims. This shortens the context and supplies evidence selected with the answers already known. It cannot establish normal retrieval performance or prove absence from unseen text.
- C divides exactly the same 23 spans into 80 verbatim slices labeled by role. The field boundaries were marked without viewing the chosen claims. Recombination recovers every character. The role assignments have no independent human validation.

This small balanced sample is a diagnostic. Three claims share each document and a single response per format. No banking accuracy estimate follows. The eight banking windows still need independent review. Before changing the pipeline, collect blinded decisions and acceptable citations for those windows, keep unresolved disagreements visible and reserve fresh bank and regulatory document families for a prospective test. No review app, demo or deployment defaults changed.

## Verification

The raw answers were independently recounted against the source dataset and matched the archive on all 216 decisions and exact citation sets. The Phase 25, Phase 26 and document test suites passed 212 tests, with one existing configuration warning for `asyncio_mode`. Local browser checks exercised all 216 combinations at desktop width and in a 390-pixel frame.

## Reproduce locally

Run from the checkout root with the benchmark dependencies. The first command scores the archived responses offline. Supply the original ContractNLI zip to also reconstruct and verify the requests. The final command produces a private offline viewer containing source excerpts. Choose a new output path on each generation.

```sh
python -m benchmark.phase26e.audit
python -m benchmark.phase26e.audit --dataset downloads/contract-nli.zip
python -m benchmark.phase26e.explorer downloads/contract-nli.zip downloads/compare.html
```

[ContractNLI](https://stanfordnlp.github.io/contract-nli/) by Yuta Koreeda and Christopher D. Manning, [2021 paper](https://aclanthology.org/2021.findings-emnlp.164/). Dataset © Hitachi America, Ltd., [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Changes include subset selection, one-based evidence IDs, field boundaries and derived scores.
