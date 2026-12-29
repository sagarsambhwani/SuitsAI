# Phase 24 · Can we recover the right evidence?

**Keep the current reader and block integration.** In the 60-document regression set, every tracked phrase was present before clause selection. A side index made more text visible, but its page windows mixed different obligations. Docling recovered more table rows in a small sample and lost some section identifiers in our export. None of these results establishes that a policy change is correct.

[Protocol](PROTOCOL.md) · [Phase 23 audit](https://github.com/sagarsambhwani/SuitsAI/blob/b36f71bf9ea5320ebcd1f43bcbc8ef170b5fa4e9/benchmark/phase23/REPORT.md) · [Known inputs](sources.json) · [Fresh inputs](fresh.json) · [Probe labels](labels.json)

## Where the evidence disappears

| Set and reader | Accepted | Pages with no suggestion | Text in suggested clauses | Target checks in page text | In a single suggestion | With review windows |
|---|---:|---:|---:|---:|---:|---:|
| [Known](regression.jsonl) · current pypdf | 53/60 | 175/1,026 | 68.31% | 17/17 | 12/17 | 17/17 |
| Known · PyMuPDF | 53/60 | 194/1,026 | 65.39% | 17/17 | 12/17 | 17/17 |
| [Fresh](holdout.jsonl) · current pypdf | 8/8 | 18/92 | 53.47% | 15/16 | 2/16 | 15/16 |
| Fresh · PyMuPDF | 8/8 | 18/92 | 55.56% | 15/16 | 3/16 | 15/16 |

The application rejects a document if any page has no readable text. Seven files failed with both readers. On the 20 original RBI documents, pypdf exposed 45.63% of nonspace characters in suggestions, PyMuPDF 45.12%. With pypdf, 107 of 240 RBI pages had no suggestions. All 1,026 accepted page results for the current reader matched the archived Phase 23 counts of characters, exposed characters and suggestions.

The unchanged selector skips blocks longer than 1,400 characters. The [review index](coverage.py) keeps its original suggestions and adds bounded page offsets for missed regions, including 160 characters of preceding context when available. This adds **718 windows** on known files and **103** on fresh ones with pypdf. It can show a human the missed text but has no authority to compare it. Showing more text can increase review effort. Character coverage uses each reader's own text as denominator and excludes rejected documents. It cannot measure omitted source text, quality of reading order or obligation recall.

## Structure checks

[Detailed outcomes](structure.jsonl) cover 16 targeted original pages and the first two pages of each fresh PDF. The 32-page Docling sample used Heron and TableFormer with OCR off. All 32 page conversions reported success. The sampled pages include the 17 original checks and the 16 fresh checks. No whole-corpus Docling score is implied.

| Diagnostic | Current pypdf | PyMuPDF | Docling |
|---|---:|---:|---:|
| Original text probes | 17/17 | 17/17 | 16/17 |
| Fresh text probes | 15/16 | 15/16 | 14/16 |
| Correct ordered cells in one row | No grid | 4/8 | 7/8 |
| Incorrect cell combinations found | No grid | 0/5 | 0/5 |
| Adjacent windows containing the intended continuation | 3/3 | 3/3 | 3/3 |
| Adjacent windows also containing unrelated evidence | 3/3 | 3/3 | 2/3 |
| Marker and note text present | 2/2 | 2/2 | 2/2 |

* **Tables.** PyMuPDF used `find_tables()`. Docling found all three original RBI rows and four of five fresh rows. It missed the ICICI index row and its text export omitted the number in RBI paragraph 4.5. The exporter reads item text and cell grids. A missing list marker could reflect our exporter. We checked consecutive cell substrings, without scoring complete headers or every merged cell.
* **Continuations.** Two 700-character slices retained separate page offsets. The ATM row crosses pages 3–4, the shadow reversal clause crosses pages 7–8 and a consent condition crosses pages 1–2. The same windows also showed unrelated content such as the following card row. These are contamination tests, not successful automatic joins. Docling text items precede the serialized tables in this diagnostic, which can affect boundaries.
* **Footnotes.** Docling labeled one of the two notes explicitly. An exploratory [marker check](footnotes.py) linked both examples using unique references and definitions. It was added after inspecting the pages. Its [results](notes.jsonl) cannot establish generalization.

## Scanned pages and independent annotations

RapidOCR at 150 DPI recovered **21 of 21 short anchors** across one visually inspected image-only page per rejected document. That leaves the rest of these documents unverified. The OCR output was never substituted into production.

For an independent text check, [OmniDocBench](https://huggingface.co/datasets/opendatalab/OmniDocBench) provides manually reviewed annotations. We used [eight pinned images](external.json), the first four eligible filenames each for English books and simplified Chinese research reports. Eligible pages had at least three non-ignored text blocks of 20 or more characters with no dollar or backslash markup. OCR matched 11/19 and 7/19 complete blocks respectively, ignoring case and whitespace. These are strict substring checks on raw images. The [18/38 result](ocr.jsonl) is separate from short banking anchors and from the official benchmark score.

## Limits and decision

* The fresh files are five bank documents from ICICI and Bank of America, two US CFR sections and a historical RBI circular visibly stamped **Withdrawn**. Use the circular only for extraction and status recognition. The sample cannot establish performance on new RBI rules. The eight file hashes were absent from the 115 previously inventoried files. Other public URLs that returned errors, HTML, duplicates or no usable PDF were excluded before freezing the eight files.
* The original [17 probes](anchors.json) were reused unchanged. The new probes were transcribed from rendered pages by the coding assistant before scoring. They are diagnostics without independent banking adjudication. The new sample is now retired from blind use. **One frozen label is wrong.** ICICI transfer charges page 2 reads “18% considered” where the tax probe included an extra “is”. All three readers missed that probe. The published denominators retain it. No score was corrected after the fact.
* Keep the accepted application, prompts, retrieval, demo and release branches unchanged. No independent banking evidence confirms complete obligations, correct amendment applicability or proposed changes. The next experiment should isolate row and paragraph boundaries, preserve linked page citations and reject adjacent unrelated material. Test before promotion with fresh, independently labeled positive and negative cases.

## Verification

The two complete runs of the coverage script produced byte-identical JSONL files on both splits. All 19 targeted tests passed (13 benchmark checks and six existing document tests). Pytest warned that the isolated environment lacks the asyncio configuration plugin. The selected tests are synchronous. No full application or live model comparison was rerun.

## Reproduce

Run `python -m benchmark.phase24.audit` from the repository root to verify the committed results without model downloads. Run `python -m pytest -q benchmark/phase24/test_ingestion.py checks/test_documents.py` with the four original PDF fixtures in `downloads/` for the existing document tests.

The experiment used Python 3.12.13 on Windows in a separate environment with [pinned dependencies](requirements.txt). Match each PDF hash in the two manifests and save as `downloads/docs/<id>.pdf`. The [external manifest](external.json) pins the annotation JSON and images. Store `OmniDocBench.json` and the eight images by filename in `downloads/`. Pre-cache Hugging Face snapshots `docling-project/docling-layout-heron@8f39ad3c0b4c58e9c2d2c84a38465abf757272d8` and `docling-project/docling-models@fc0f2d45e2218ea24bce5045f58a389aed16dc23` for offline conversion. Model files, private environments, extracted text and source PDFs are excluded from Git.

```powershell
python -m benchmark.phase24.coverage sources downloads/regression.jsonl
python -m benchmark.phase24.coverage fresh downloads/holdout.jsonl
python -m benchmark.phase24.layout
python -m benchmark.phase24.structure downloads/layout downloads/structure.jsonl
python -m benchmark.phase24.ocr > downloads/ocr.jsonl
python -m benchmark.phase24.footnotes > downloads/notes.jsonl
```

Use unused output paths. The layout step regenerates local intermediate files. Parser warnings included duplicate PDF dictionary keys and MuPDF stitching errors. The warnings do not prove the affected pages were read correctly. This is a quality diagnostic with no latency or throughput claims.
