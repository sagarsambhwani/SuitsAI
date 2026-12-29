# Standalone PDF inventory

Run in a separate environment from the repository root with Python 3.12.

```powershell
python -m pip install -r services/inspection/requirements.txt
python -m services.inspection input.pdf inventory.json
```

Use trusted local PDFs only. This is a sequential offline diagnostic. Neither PDF library is sandboxed here. Run one process per task. The script reads at most 8,000,001 bytes, accepts files up to 8,000,000 bytes and rejects encrypted documents and PDFs over 200 pages. It stops when pypdf has returned more than 500,000 characters across the measured pages. These ceilings match the application settings. They cannot bound the work a parser does inside one page. This tool never writes the source, sends its contents to a model or calls the review service.

The output path must be new. Exit 0 indicates that measurements returned, 1 means the saved inventory contains unavailable observations, and 2 indicates invalid input, rejected limits or file errors. Parser warnings can still appear in the console. Retain them alongside the report. Warnings do not set the partial flag. File digests and geometry remain potentially sensitive even without the source text.

## Reading the JSON

- The report includes a schema version, original SHA-256 digest, byte length, both reader versions, page counts and one record per page. Order and page numbers follow the PDF, starting at one.
- A zero count or empty list records a completed measurement. A null field denotes unavailable evidence. Failures record the stage and exception class. If page counts disagree, retain both counts and skip text comparisons. Never pair those pages automatically.
- Text regions are PyMuPDF block boxes. Images retain placement boxes and pixel dimensions. Coordinates use PDF points in each unrotated page frame with the origin at the upper left and the y axis pointing down. The original rotation is separate. Table boxes, rows and columns are suggestions from the library's default detector.
- `marks` counts drawing operations, including paths, text and images. A line chart and a table may both have paths. A form may have table-like ruling. There is no inferred document type.
- `overlaps_text` means an image rectangle intersects at least one nonblank text line rectangle. A page number or watermark can overlap an otherwise unreadable scan. Absence of overlap can equally indicate a logo or a missing text region.
- `difference` compares the nonspace Unicode sequence and counts unmatched character occurrences in each direction. Matching counts can hide different reading orders. Both readers can miss the same content. The diagnostic measures disagreement without choosing an authoritative reader.

The program deliberately has no domain vocabulary, ranking, thresholds for text sufficiency or automatic OCR decisions. It provides observations to later experiments. The [evaluation report](../../benchmark/phase25a/REPORT.md) records the tested limits.
