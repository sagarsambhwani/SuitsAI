# Phase 26F · Bank policy retrieval from original PDFs

**Zero of ten selected reference passages reached ranking intact.** The earliest measurable problem is passage availability. The comparison model never received a first suggestion satisfying the provisional reference. This run cannot estimate its accuracy given the right evidence.

[Protocol](PROTOCOL.md) · [Source URLs and hashes](sources.json) · [Provisional references](references.json) · [Responses and locations](responses.jsonl) · [Stage breakdown](results.json)

## What ran

The [RBI commercial bank conduct direction](https://www.rbi.org.in/Scripts/BS_ViewMasDirections.aspx?id=13140) updated October 1, 2026 was compared to ten older bank documents from six banks. This is an exercise in identifying changes across dated snapshots. Policies may have since changed. No claim about current legal compliance or bank operations follows. A withdrawn predecessor and an ambiguously dated policy were excluded. The eleven file hashes were absent from the previous benchmark files. Similar content across editions and institutions is expected.

Each pair starts with an analyst-selected RBI paragraph or subparagraph, as required by the app. We used the default PDF reader, policy segmentation, candidate filters, Nomic embeddings, first suggestion, citation validation and review workflow with an in-memory event sink. The comparison model was Qwen2.5 1.5B. No model, prompt, application code or threshold was changed. This exercise excludes automatic rule discovery, persistence, reviewer approval and the UI. The earlier experimental OCR workflow is separate.

| Step | Pairs remaining | What happened |
|---|---:|---|
| Original files | 10 | One rule and one policy per case |
| Policy ingested and all reference anchors on expected page | 8 | Two scanned PDFs rejected |
| One passage retained all anchors | 4 | Four passages omitted or split |
| Eligible for ranking | 0 | Four excluded before embedding |
| Top three with intact reference | 0 | Seven cases received suggestions, one had none |
| Supported first-choice judgment | 0 | All seven reviews returned insufficient |

Five reviews called the comparison model and all five returned unknown. Two stopped at the scope checks. The first suggestions passed document identity and quote location checks in all seven reviews. Verifying a quotation did not establish its relevance. The two provisional gaps yielded one ingestion failure and one abstention. No false clearances or false alarms could be measured meaningfully with zero decisive results.

## Case audit

Page numbers refer to physical PDF pages. The retrieval test requires all predeclared anchors on one reference page in one suggestion. Equivalent evidence elsewhere can be missed by that test. The reference judgments were prepared before ranking using a second reader and visual inspection. They have not been independently adjudicated.

| Bank and policy | RBI ¶ | Reference page | Provisional | First loss | Suggested pages in order |
|---|---:|---:|---|---|---|
| Central Bank of India claims 2024–25 | 289 | 3 | Gap | No recognized action or bound in 980 characters | 21, 21, 22 |
| Central Bank of India claims 2023–24 | 289 | 3 | Gap | Scan rejected | — |
| Central Bank of India compensation | 11(1) | 2 | Match on inclusion only | Scan rejected | — |
| Nainital claims, 2024 PDF | 319 | 3 | Uncertain | 2,139 characters dropped | 19, 28, 21 |
| Nainital missing persons, 2025 PDF | 298 | 19 | Match on police documents only | Threshold and police records separated | 28, 20, 21 |
| DCB deposit summary | 319 | 1 | Uncertain | 2,018 characters dropped | None |
| City Union deposits | 210 | 38 | Match | No recognized action or bound in 70 characters | 37, 37, 40 |
| Dhanlaxmi dormant accounts | 210 | 7 | Match | Neighboring ATM material triggered a different event | 3, 9 |
| Dhanlaxmi deposits | 195 | 25 | Match | No recognized action or bound in 1,298 characters | 25, 28, 11 |
| Deutsche Bank India inoperative accounts | 194 | 2 | Match | 2,847 characters dropped | 3, 1, 4 |

The DCB summary gives only a topic heading. Retrieving it would still leave the deadline unresolved. Paragraph 289 needs context from pages 81–82. In the 2024–25 claims case the raw model attributed a monetary threshold to the rule even though the supplied rule contained no figure. The workflow withheld a decision. Preserve this as a potential attribution failure.

## Recommended next experiment

Measure coverage before ranking. In an isolated comparison, preserve long sections in overlapping, source-located pieces, keep links to adjacent clauses and compare the existing filters with a broader candidate pool. Retain the same verification checks when deciding a finding. Measure candidate coverage, top-three relevance, wrong-event retrieval and false clearances separately. Track scanned files in a separate OCR path. Treat these ten examples as regression cases and reserve new document families for prospective validation. Avoid adding vocabulary tailored to the ten cases.

## Verification and independent review

The Phase 26 suites passed 105 tests with one existing asyncio_mode configuration warning. The offline recount verified the original file hashes, paragraph offsets, candidate membership, passage hashes, order by saved similarity and stage counts. It does not recreate the model outputs. A local Chrome check exercised the blank form and export action using synthetic input.

With the original PDFs named by their source IDs in downloads, run from the repository root.

```sh
python -m benchmark.phase26f.audit downloads
python -m pytest -q benchmark/phase26f
python -m benchmark.phase26f.blind downloads
python -m benchmark.phase26f.blind downloads/first.json downloads/second.json
```

Give each reviewer only the generated review.html and eleven matching PDF files. Keep this report, labels and outputs hidden. Use independently completed forms. The importer checks source IDs, hashes, page range, reviewer IDs and completeness. Matching decisions and primary pages are only a preliminary agreement check. Verify the reviewers' independence and supporting quotations separately. Have a third reviewer resolve disagreements or retain them as uncertain. Preserve the original labels. No reviewer exports were supplied.

To repeat live in a separate environment with both default models locally available, set REVIEW_PORT to its Ollama port and run `python -m benchmark.phase26f.run downloads downloads/new.jsonl`. Use a fresh output path. The archived run is fixed.
