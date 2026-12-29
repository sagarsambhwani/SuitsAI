# Independent PDF extraction

Stage 25B is an offline experiment for trusted PDFs. It never writes to the review database, modifies the source, chooses a reader or approves a citation. The result contains original document text. Keep raw files, traces and inventories in private storage outside Git. The parsers run in-process without a sandbox.

## Run locally

Use Python 3.12 from the repository root. For the default readers, install `services/inspection/requirements.txt`. For all four, use `services/extraction/requirements.txt` in a separate environment. Pre-cache the layout and table model snapshots listed in the [evaluation](../../benchmark/phase25b/REPORT.md). RapidOCR uses its packaged ONNX weights in the tested environment. Use a network-isolated environment for sensitive documents.

```powershell
python -m services.extraction input.pdf downloads/native.json
python -m services.inspection input.pdf downloads/inventory.json
python -m services.extraction input.pdf downloads/check.json --inventory downloads/inventory.json
$env:HF_HUB_OFFLINE = '1'
python -m services.extraction input.pdf downloads/pages.json --pages 1 2 --readers pypdf pymupdf docling rapidocr
```

Use a new output path and one-based page numbers. With no selection, all pages enter both native readers. The optional models only run on explicit request. The inventory check runs **after** extraction. It refuses changed sources, unresolved page sequences and version drift. Each signed delta is the extraction count minus the inspection count, ignoring whitespace. A null delta means a measurement is unavailable. Zero does not guarantee identical characters or order.

## Result contract

- Source hash, versions and separate counts identify each run. The two native readers supply page counts. At least one must open the file. A count mismatch disables pairwise comparisons. Counts alone cannot detect every ordering error.
- Each selected page has one independent entry per requested reader. `ok` means nonblank output, `blank` records no nonspace text, and `failed` reports an error class or limit. Technical failures set `partial` and return exit code 1. CLI input or output errors return 2. Blank text stays in the denominator without causing a technical failure.
- Each fragment carries a SHA-256 digest and a half-open Unicode character interval in **its own reader's page output**. For a fragment s in output o, the text is `o["text"][s["start"]:s["end"]]`. Hashes support reproducibility. Re-extraction and visual review are still required to establish a correct quote.
- pypdf preserves the whole page string. PyMuPDF preserves text blocks in extraction order with unrotated page coordinates. Docling runs one page per request with internal OCR disabled. It serializes layout text and table cells in item order and records available geometry. Cell indices are zero-based, with exclusive ends. A cell without a box uses a labeled table-level box. Structure and markers can be lost. RapidOCR uses PyMuPDF to render the page at 150 DPI and returns polygons in rendered pixels with confidence values. These coordinates cannot be joined across readers without transformations.
- The four outputs are separate observations. They can share a PDF engine or other dependencies. All nonblank pairs expose strict equality and equality after removing whitespace, preserving case and punctuation. Missing, blank or failed evidence yields null comparisons. Agreement is not a correctness score.
- Limits are 8,000,000 bytes, 200 pages, 500,000 output characters per reader across selected pages and 20 million pixels per OCR rendering. If a reader exceeds the character budget its remaining pages report a limit error. Encrypted PDFs are rejected. Parser warnings can occur without exceptions. The limits do not bound all memory or computation inside third-party parsers.

Use `extract_pdf(raw, readers=..., pages=...)` for the same operation from Python. Run model workloads sequentially. No full-document claim follows from selected pages. See the [frozen protocol](../../benchmark/phase25b/PROTOCOL.md).
