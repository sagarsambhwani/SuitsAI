# Phase 25C · Offline structure index

Build a separate index for one trusted [25B extraction](../extraction/README.md). The index contains sensitive document text. Keep it private. No database, search index, citation, review event or compliance determination is changed.

```powershell
$env:HF_HUB_OFFLINE = '1'
python -m services.extraction input.pdf downloads/read.json --readers pypdf pymupdf docling --layout-roles
python -m services.structure downloads/read.json downloads/structure.json
```

Use a new path for each output. The offline Docling cache and dependencies are described in the extraction README. Add `rapidocr` explicitly to the reader list for scans. Old reports still work. Without Docling, the index retains fragments and order proposals and flags the missing layout. Without explicit header flags, it makes no assumption that the first row is a header. The new opt-in flag affects metadata only.

## What to inspect

* `source` is the SHA-256 identifier for the PDF. A fragment key such as `3:docling:7` is local to that index. The source, page, reader and original half-open interval together locate the fragment. `span` preserves original metadata and its text digest. `pages[].readers` preserves the frame and page text hash. The builder checks hashes and span coverage against the supplied JSON. Re-reading the PDF and verifying a citation belong to 25D.
* `canonical` proposes a pypdf interval only if the non-whitespace sequence occurs exactly once on that page. This is text alignment, with no guarantee of visual correspondence. No OCR text replaces native text. Repeated, absent or conflicting sequences stay visible. Per-reader coverage measures the native characters outside the union of proposed intervals. It cannot detect information missing in every reader.
* `region` is the bounding box normalized within the source reader's frame. Boxes for entire tables never stand in for cell boxes. No cross-reader geometry is fused. Each order proposal uses vertical gutters then horizontal bands, with no inferred order inside an overlapping group. Rotated, unrotated-coordinate blocks stay grouped. This heuristic assumes left-to-right layouts. It cannot establish order in every multi-column page.
* `sections` group Docling paragraph, list and cell fragments after a labeled heading on the same page in the model's stream order. Section membership is tentative. No hidden heading levels or missing paragraph breaks are invented.
* `tables` retain half-open row and column spans. A vertically merged cell has one identity referenced by each covered row. Header candidates require a model role and a containing interval on the relevant axis. Overlaps, partial header coverage and missing column headers enter `review`. Empty cells omitted by extraction cannot be restored reliably. The model may mislabel a header.
* `notes` require an explicit marker and one later labeled definition in the same section and page. The current notation covers bracketed numbers, stars, dagger symbols and superscript digits. Unmarked notes, ambiguous targets and possible next-page definitions stay open. Consecutive-page table boundaries are recorded as candidates, unresolved or blocked, never merged. A new heading or other intervening material blocks linking. Skipped pages remain listed.
* `review` is a list of diagnostics for manual inspection. They are not compliance findings. A successful CLI exit means the index was written, even if evidence remains unresolved.

See the [independent table audit](../../benchmark/phase25c/REPORT.md) for measurements and limits.
