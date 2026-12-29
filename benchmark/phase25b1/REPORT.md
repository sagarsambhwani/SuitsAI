# Phase 25B.1 · Independent OCR audit

**Keep OCR evidence provisional.** RapidOCR preserved the selected values on the loan templates. It could not process five of the 24 receipt scans. Even among readable scans, enough text differed from the reference to require independent checks before relying on a value.

[Protocol](PROTOCOL.md) · [Sources and hashes](sources.json) · [Cases](cases.json) · [Regions](forms.json) · [Measurements](measurements.json)

## Full-page transcript comparison

| SROIE test scans | Character edits / reference characters | Word edits / reference words | Exact date token | Exact total token |
|---|---:|---:|---:|---:|
| All 24, failures counted as empty | 5,116 / 14,781 (34.61%) | 1,190 / 2,606 (45.66%) | 12/24 | 14/24 |
| 19 with OCR text | 2,315 / 11,980 (19.32%) | 741 / 2,157 (34.35%) | 12/19 | 14/19 |

Every scan used the same image-to-PDF placement at 150 DPI. Five scans at 4,961 × 7,016 pixels exceeded the reader's 20 million rendered pixel limit. The adapter returned a ValueError on each. This is a constraint of the adapter and the test placement. PDF page dimensions can change the rendered pixel count. No pages were resized to rescue an error. There were no additional blank outputs.

Among 19 returned transcripts there were 407 character substitutions, 762 deletions and 1,146 insertions. Word counts were 344 substitutions, 220 deletions and 177 insertions. Comparing token counts without order gives 400 missing and 357 extra tokens, including punctuation, merged words and annotation differences. Extra tokens alone do not prove hallucination.

These corpus-level edit rates include segmentation and reading order. The reference follows the dataset's supplied line sequence. Predictions follow the reader's original order. Both use NFC normalization, case folding and collapsed whitespace. The rates measure discrepancy against the annotations, including any errors in the annotations. They do not isolate the recognition network.

### Checks added after observing the first pass

The frozen single-token test misses any amount written as multiple tokens. Three of 19 total labels included multiple words. Four total labels were absent as individual tokens even in their own supplied transcripts. Counting exact whitespace-bounded phrases separately found 17/19 totals in OCR and 18/19 in the labels. Dates matched 12/19 as bounded phrases and 19/19 as substrings. A substring can be attached to adjacent text. None of these receipt checks establish that a value belongs to the intended field.

On 11 of 19 pages, at least two uniquely occurring label strings appeared in a different order in OCR. For example, `X51006619766` had 368 character edits over 918 reference characters, yet only five missing and nine extra tokens ignoring order. An order difference can originate in either sequence. These checks explain why page distance can be high. They do not revise the frozen results or attribute a specific share of error to reading order.

## Financial fields in place

| CFPB sample | Original | Image-only at 75 DPI |
|---|---:|---:|
| Fixed-rate purchase H24B | 6/6 | 6/6 |
| Adjustable-rate purchase H24C | 6/6 | 6/6 |
| Refinance H24D | 6/6 | 6/6 |

Each field had to match exactly inside its predeclared region. The targets were the issue date, principal, interest rate, monthly principal and interest, closing costs and cash to close. Each region was drawn from a Poppler rendering before inference. Punctuation, currency, decimals and percentages mattered. A missing prediction would count as a miss. These are 18 fields repeated at two qualities on one shared template, with the same date. The original PDFs also went through OCR. The native PDF text was never used as an answer key.

**Scope.** Receipts test real scan noise, while the forms test isolated values at known locations. Neither measures accuracy on Indian bank policies or the discovery of obligations, negations, table relationships or exceptions. Public data may have been seen during model training. Use new, independently transcribed policy pages for release evaluation. Until then, expose failed pages and retain the source image location for review. No automatic routing or changes to the application.

## Reproduction

The [protocol and field labels](https://github.com/sagarsambhwani/SuitsAI/commit/4c6ebc7) and [input identities](https://github.com/sagarsambhwani/SuitsAI/commit/d2bd4f8) were frozen before inference. No source hash overlapped the 79-file Phase 25B manifest, the earlier 115 unique historical PDFs or the exposure manifests. Retire these 27 source documents from future blind tests. Model weights, software versions and per-input results are included in the measurements. Two independent runs in separate processes produced identical JSON values on 30/30 cases, including failures. This is an accuracy audit with no timing comparison.

From the repository root, use `python -m benchmark.phase25b1.audit` to validate the archive and recompute the totals with the native inspection dependencies and ReportLab. For a full rerun, use a fresh worktree and CPython 3.12.13 with [the benchmark dependencies](requirements.txt). Place the four files from [sources.json](sources.json) in `downloads/` under their listed names. Pre-cache the three RapidOCR ONNX files listed in [measurements.json](measurements.json) in the package models directory. Use the same unmodified reader and a clean three-file cache. The first command verifies file digests and rebuilds the locked input PDFs. Raw runs are write-once and ignored by Git.

```powershell
python -m benchmark.phase25b1.run
python -m benchmark.phase25b1.run downloads/first
python -m benchmark.phase25b1.run downloads/second
python -m benchmark.phase25b1.audit --measure
python -m pytest -q benchmark/phase25b1 benchmark/phase25b/test_extraction.py benchmark/phase25a/test_inspection.py
```

The selected suite passed 47 tests. Pytest warned about the existing asyncio configuration. These tests were synchronous. The review app and compliance reasoning were outside the test scope.
