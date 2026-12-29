# Phase 25B · Independent extraction

**Keep the outputs separate.** A reader can recover a phrase without capturing its row, exception or scope. No parser routing, text fusion, approval logic or review-app behavior was introduced.

[Extraction CLI and JSON contract](../../services/extraction/README.md) · [Frozen protocol](PROTOCOL.md) · [Inputs](manifest.json) · [Known cases](known_checks.json) · [New cases](fresh_checks.json)

## Full native run

Both native readers processed the same **1,394 pages from 76 eligible files**. The [archived observations](native.jsonl) include all three additional PDFs rejected by the 8,000,000-byte ceiling. Page counts matched on all 76 eligible files. The batch logged duplicate PDF metadata keys and MuPDF stitching warnings. A returned result does not certify that the page was read correctly.

| Outcome | Pages |
|---|---:|
| Identical nonblank text including whitespace | 2 |
| Same nonspace characters in order, different whitespace | 1,141 |
| Different after removing whitespace | 57 |
| Both readers blank | 187 |
| Only PyMuPDF returned text | 7 |
| **Total** | **1,394** |

The last seven pages belong to the same archive example flagged in Phase 25A. The 187 double blanks include 92 prior pages and all 95 pages of a newly acquired archive scan. Blank is a measurement and remains distinct from technical failure. The 57 nonspace disagreements may involve reading order, punctuation, symbols or missing text. These are candidates for inspection without any assumption about which output is authoritative.

## Matched comparison

The [matched set](matched.jsonl) covers 25 pages across 18 PDFs. For each reader, we checked 17 previously seen text groups, 21 short phrases from seven previously seen scan pages, and eight newly transcribed phrases on four new first pages. All terms in a group must occur on the page. We ignore whitespace and case only. These denominators differ in task and difficulty. A miss includes blank or unavailable output. No other reader supplies a replacement.

| Reader | Known text groups | Known scan phrases | New first-page phrases | Nonblank / blank / failed pages |
|---|---:|---:|---:|---:|
| pypdf | 17/17 | 0/21 | 6/8 | 17 / 8 / 0 |
| PyMuPDF | 17/17 | 0/21 | 6/8 | 17 / 8 / 0 |
| Docling without OCR | 16/17 | 0/21 | 2/8 | 16 / 8 / 1 |
| RapidOCR | 17/17 | 21/21 | 8/8 | 25 / 0 / 0 |

* The two native readers missed both new archive phrases. RapidOCR found both, but only the first of the 95 pages was checked with OCR.
* Docling retained “day of transaction” on page 3 of `0ed79` yet its output lacked the exact clause marker `4.5.`. It found both FDIC phrases, missed both NIST handbook phrases despite returning text and returned a blank for the new archive scan.
* Docling failed on the first page of NIST `2eeae257c9` with a `ValueError`. An isolated rerun reproduced the cause. Our adapter rejected an item with multiple source locations, so the whole page was unavailable to that reader. Both phrases count as misses.
* RapidOCR matched every short check. The experiment did not measure character error rates, link amounts to table headers, test footnote scope or verify obligations. These scores cannot justify an automatic reader choice.

The next experiment should check whether extracted fragments retain row, header, note and cross-page relationships. Keep ambiguous links visible and test against independently labeled layouts.

## Limits and reproducibility

The four adapters were frozen in `90a8e73`. The [new first-page labels](fresh_checks.json) were recorded in `a82462a` from independent Poppler renderings before scoring. They are assistant transcriptions without human adjudication. The native run began before these labels were recorded. Its extracted text was not used to write them. The full and selected native outputs were checked for identical values and offsets on all 25 matched pages. The 25A comparison option and audit code were added separately, without changing the readers.

The 68 Phase 24 files and six Phase 25A inputs are regression controls. [Five newly downloaded PDF hashes](fresh.json) were absent from those sets and the 115-file historical inventory. The fifth new PDF exceeded the size ceiling. A separate Bank of England URL returned HTTP 403 before any PDF could be obtained. The four eligible new PDFs are one FDIC guide, one National Archives scan and two NIST documents. These are a small cross-domain check. They do not establish performance on unseen Indian bank obligations. Retire these files from blind testing.

Use the pinned [Phase 24 environment](https://github.com/sagarsambhwani/SuitsAI/blob/71a1087254388bfe96de8cc2765d324e35815971/benchmark/phase24/requirements.txt) with Python 3.12.13. For offline Docling conversion use the cached snapshots `docling-project/docling-layout-heron@8f39ad3c0b4c58e9c2d2c84a38465abf757272d8` and `docling-project/docling-models@fc0f2d45e2218ea24bce5045f58a389aed16dc23`. OCR used the default RapidOCR 3.10.1 ONNX weights at 150 DPI. Docling ran on individual pages with TableFormer accurate and OCR disabled. No speed comparison was made.

**Replay archived scores** with `python -m benchmark.phase25b.audit`. This checks IDs, page coverage, statuses and label accounting. Revalidating every character span requires the private outputs. To regenerate them, place hash-matched `<id>.pdf` files in `downloads/docs/`. Use the [original](https://github.com/sagarsambhwani/SuitsAI/blob/71a1087254388bfe96de8cc2765d324e35815971/benchmark/phase24/sources.json) and [additional](https://github.com/sagarsambhwani/SuitsAI/blob/71a1087254388bfe96de8cc2765d324e35815971/benchmark/phase24/fresh.json) Phase 24 manifests, [Phase 25A](../phase25a/transfer.json) and [Phase 25B](fresh.json). Use a new output directory for each replay.

```powershell
$env:HF_HUB_OFFLINE = '1'
python -m benchmark.phase25b.run native downloads/replay/native
python -m benchmark.phase25b.run matched downloads/replay/matched
python -m benchmark.phase25b.audit --raw downloads/replay --folder downloads/replay
python -m pytest -q benchmark/phase25b/test_extraction.py benchmark/phase25a/test_inspection.py checks/test_documents.py
```

The 42 selected tests passed. The existing document tests need the four legacy fixtures in `downloads/`. Pytest warned about an unavailable async plugin setting. These tests were synchronous. The legacy app suite and live reasoning models were outside this phase.
