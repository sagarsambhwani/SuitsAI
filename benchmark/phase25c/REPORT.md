# Phase 25C · Document structure audit

**Keep the index offline.** On 12 new pages, 763 of 848 reference neighbor pairs were recovered exactly. This establishes a baseline for preserving values together. It does not verify that a clause was interpreted correctly or that any citation is ready for a reviewer.

[How to build the index](../../services/structure/README.md) · [Frozen protocol](PROTOCOL.md) · [Sample](manifest.json) · [Measurements](results.json) · [Prior sample replay](regression.json)

## Independent table sample

We used the [corrected ICDAR 2013 Table Competition dataset](https://huggingface.co/datasets/bsmock/ICDAR-2013-Table-Competition-Corrected) with the EU and US competition splits. We took the first annotated page from each of six PDFs per split, selected by sorted PDF digest. No input PDF hash matched the earlier 115 historical files, Phase 25B manifest, 25B.1 sources or exposure manifests. This checks document identity only. Model training exposure is unknown. Retire all 12 selected documents from future blind tests.

| Page-local measure | Matched | Reference | Predicted | Recall | Precision |
|---|---:|---:|---:|---:|---:|
| Nonempty cell text | 919 | 984 | 985 | 93.39% | 93.30% |
| Text plus row and column span lengths | 915 | 984 | 985 | 92.99% | 92.89% |
| Ordered adjacent cell texts in a row | 763 | 848 | 845 | 89.98% | 90.30% |

All 12 pages returned text from all three readers. Docling proposed 13 tables and 1,441 cell-to-header bindings across both axes. The dataset scores above do **not** measure header accuracy. No multi-page table with distinct page numbers appeared in the selected competition split annotations. Model flags, heading recognition, footnotes and continuation links still need independent testing.

| Split | Cell text recovered | Row neighbors recovered |
|---|---:|---:|
| EU | 404 / 425 | 334 / 367 |
| US | 515 / 559 | 429 / 481 |

We compared multisets per page, so an occurrence cannot be reused to match multiple copies. Absolute position and table ID are not scored. Repeated text can match in a different place. Consecutive nonempty cells within the same table form a pair in each covered row. A cell spanning rows participates in each, and a conflicted predicted row produces no pairs. Reading the text incorrectly also loses a pair. These counts do not isolate topology errors. The two largest pages account for 443 of the 848 reference pairs.

**Preserved failure.** The lowest-scoring page was `us-015`, PDF page 2. Only 1/10 pairs matched. After scoring, all ten left texts matched in order, but all nine body rows had a leading bullet in the right cell decoded as U+00B7 instead of the reference U+2022. Other text differences are possible. Poppler's visual check reported missing display fonts. We kept punctuation and case exact, ignoring whitespace only. No parser or scoring rule was changed to recover this example.

## Prior sample replay

The previous [Phase 25B](../phase25b/REPORT.md) sample supplied 25 selected pages in 18 PDFs. All 2,015 input fragments retained their original reader metadata and exact text slices. The index proposed 29 sections and eight tables. No note links were established on this replay. The original reports lack explicit header flags. The index recorded missing column headers for all eight tables and retained unavailable layout on nine pages, including the earlier failed conversion.

The known RBI example `0ed79` on pages 3–4 exposed a blocked table boundary. A caption followed the four cells on page 3 in the layout stream. Page 4 began with a single cell. We added reporting for adjacent boundaries blocked by intervening material, collisions or incompatible layouts before scoring the independent pages. The review item keeps all six fragments and the reason. The system does not attach that lone cell to a particular obligation. This fixture is a development example. It supplies no blind score.

## Reproduce

The protocol was committed at `98822c6`, sample and opt-in role metadata at `dc343cc`, initial structure implementation at `6577225`, and audit and blocked-boundary reporting at `389965c`. Model extraction ran independently of the subsequent link code. The link implementation and scorer were committed before collecting metrics. No reader selection, OCR fallback, bank-specific logic or changes to the review app.

Use Python 3.12.13 and the [Phase 25B environment and cached weights](../phase25b/REPORT.md). The original offline run used pypdf 6.14.2, PyMuPDF 1.28.2 and Docling 2.159.2 with TableFormer accurate and OCR disabled. The PDF reader warned about invalid object pointers on some files. A returned page alone cannot establish correct capture.

Run `python -m benchmark.phase25c.audit` to replay committed counts. For a full rerun use a fresh worktree. Save the [pinned archive](https://huggingface.co/datasets/bsmock/ICDAR-2013-Table-Competition-Corrected/resolve/bdb9585690d261e568fd86e3db78df5f24fbf3ae/ICDAR-2013-Table-Competition-Corrected.tar.gz) in `downloads/icdar.tar.gz`. Preparation verifies the archive digest before reading the exact PDF and XML members. The extractor receives only PDF bytes and page numbers. The XML comparison runs separately.

```powershell
$env:HF_HUB_OFFLINE = '1'
python -m benchmark.phase25c.run prepare
python -m benchmark.phase25c.run extract
python -m benchmark.phase25c.audit --raw
python -m pytest -q benchmark/phase25c benchmark/phase25a/test_inspection.py benchmark/phase25b/test_extraction.py
```

To also verify the prior replay, add `--matched PATH` pointing to the private 25B matched outputs. The 56 selected tests passed, including 20 new structure and scoring controls. Pytest warned about the existing asyncio configuration. These tests were synchronous. No live reasoning or release validation ran.
