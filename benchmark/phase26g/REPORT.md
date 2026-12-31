# Phase 26G · Preserving evidence before search

The experimental index retained the target wording in all eight earlier native-text cases that the original pipeline dropped. It also recovered searchable text from both scanned PDFs. Retrieval still exposes irrelevant passages and uncertain figures. Keep approval and compliance decisions separate from search.

[Protocol](PROTOCOL.md) · [First ten cases](../phase26f/references.json) · [Fresh locations](fresh.json) · [Fresh PDFs](sources.json) · [Rankings and passage hashes](results.json) · [Recount](metrics.json) · [Frozen embedding scores](scores.json)

## Where did the references appear?

Each row counts questions. Eligible means that one candidate contains all frozen phrases on the designated page. First and top three apply the same test to the ranked results. Case and whitespace are normalized. No second chances for an alternative page. No model judgment, OCR correction, page number or anchor is used by the rankers.

| Group | Ranking | Eligible | First | Top three |
|---|---|---:|---:|---:|
| Earlier | Original | 0/10 | 0/10 | 0/10 |
| Earlier | Broader Nomic | 9/10 | 5/10 | 6/10 |
| Earlier | BM25 | 9/10 | 7/10 | 8/10 |
| Earlier | Combined | 9/10 | 5/10 | 8/10 |
| Fresh | Original | 2/8 | 2/8 | 2/8 |
| Fresh | Broader Nomic | 8/8 | 7/8 | 7/8 |
| Fresh | BM25 | 8/8 | 7/8 | 8/8 |
| Fresh | Combined | 8/8 | 7/8 | 8/8 |

The eight fresh questions use four PDFs, two questions each. The banks and products differ, and the commercial bank direction is only a source of retrieval queries. Do not infer applicability. Three of the eight questions use paragraph 210. Five sets of anchor phrases also occurred together on a page in earlier native-text policies. The small, selected sample cannot establish bank-wide performance. Only the policies are new, and the original rule document is reused.

## What changed

- The default is the frozen Phase 26F run for the ten earlier cases. On the new PDFs we ran the original candidate filter and equivalent normalized Nomic dot-product ranking. The broader search uses the same local embedding model, with all source windows eligible.
- The index emits page-local windows of at most 960 characters, overlapping by at least 320 where split. It records previous and next locations without combining their contents into a citation. Missing pages break links. Native offsets and OCR geometry stay separate.
- Keywords use BM25. Combined ranking adds reciprocal ranks with a constant of 60. A zero lexical score receives no lexical vote. Both are separate measurements. Fusion can push a correct first result down.
- RapidOCR at 150 DPI supplies only pages blank in the native reader. The OCR run used RapidOCR 3.10.1 and ONNX Runtime 1.32.0. 73 scan pages were processed. 73 had nonblank OCR text. 0 remained unavailable.
- The comparison changes windowing and eligibility together. A gain does not isolate which change mattered. The normal app, guardrails, comparison model and approval workflow remain unchanged.

## Inspect the misses

- **Central Bank claims, 2023–24, paragraph 289.** The first dense suggestion was a missing-person procedure on PDF page 19, the wrong event. The second suggestion located section 1.2 on page 3. Its OCR says 103000 where the earlier visual reference and section 1.1 indicate 100000. The scan is blurred. RapidOCR reported 0.98497 for that line. Another occurrence earlier on the same page can satisfy page-level anchors, but the target passage fails the frozen single-span test. Do not treat OCR confidence as verification of a number.
- **Central Bank claims, 2024–25.** Dense search placed the correct section first. Combining the rankings moved it to third. The eligibility threshold and exceptions are on other RBI pages. No conclusion about a policy change follows from this passage alone.
- **Nainital missing persons.** Dense search retrieved a related court-order discussion on page 13 and missed the police-document exception on page 19. Keywords found it first.
- **Dhanlaxmi reactivation.** The dense result on page 6 also prohibits an activation fee. It fails the reference for page 7. Preserve the strict score and seek independent confirmation of this alternative.
- **DCB summary.** A reference hit here is a relevant heading. It cannot answer the timing question.
- **Model Bank activation fee.** Dense search ranked the introduction first and the only window with both fee anchors last of four. Keyword search found it first. Model Bank is the name of the institution.

Review of these examples was qualitative. It did not independently label every returned passage or measure false compliance decisions. A hit may still lack conditions, scope or numerically faithful text.

## Next experiment

Freeze new cross-topic cases with independent reviewers. Mark all acceptable evidence, including alternatives and linked definitions. Include nearby wrong events and deliberately absent answers. Compare the same ranker with and without each change. Measure inappropriate first choices and missed exceptions alongside retrieval. Keep numerical OCR discrepancies pending visual review.

## Checks

The Phase 26 suites passed 118 tests with an existing pytest configuration warning for asyncio_mode. Local Chrome checks covered all 72 method and question combinations at 390 and 1,100 pixels. The private viewer uses the source PDFs, shows neighboring text separately and flags scanned results. The top-three total for both keyword and combined ranking was 16 of 18. Keywords placed 14 first versus 12 for the combined method. This is a retrieval result on provisional reference phrases, not a score for compliance detection.

## Running locally

Run from the checkout root with the prior extraction and review dependencies. Use the exact files identified in the [original source list](../phase26f/sources.json) and [additional list](sources.json), named by their keys. The first command only recounts the archived results. The optional experimental search accepts an arbitrary local PDF and query. Omit `--ocr` for native text only. The lexical mode requires no model server for ranking.

```sh
python -m benchmark.phase26g.audit
python -m services.review.experimental_search downloads/csb.pdf "activation charges" --method lexical --ocr
```

Use an empty working downloads directory containing the four fresh PDFs, with the earlier eleven PDFs in $OLD. Below are the commands for re-extraction, verification and a private viewer. Cached outputs are exclusive-create. The full replay checks reader and page fingerprints, including OCR geometry, so runtime differences may surface as drift. Never commit the generated viewer, extracted passages or PDFs.

```sh
python -m benchmark.phase26g.prepare "$OLD" master central comp central24 nainital nainitalold dcb cub dormant dhan deutsche csb goa jio model
python -m benchmark.phase26g.audit "$OLD"
python -m benchmark.phase26g.viewer "$OLD" downloads/compare.html
```

For a new live run use a local Ollama server with nomic-embed-text:latest and set REVIEW_PORT if necessary. The benchmark runner writes new scores in downloads. The checked-in audit uses the frozen scores. Its --record mode is for a new archive only.

```sh
python -m benchmark.phase26g.run "$OLD" central comp central24 nainital nainitalold dcb cub dormant dhan deutsche csb goa jio model
```
