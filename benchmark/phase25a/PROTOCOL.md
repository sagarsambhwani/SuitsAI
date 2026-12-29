# Phase 25A · Page inventory

Freeze this protocol before running the corpus. Test whether every PDF page has a traceable inventory, including pages rejected by the application. Nothing in this experiment picks a model, joins clauses, scores compliance or modifies a review.

1. Use the existing 60 documents and eight previously seen Phase 24 files as regression inputs only. Keep the original hashes and failures. Report file errors, counts by reader, missing observations and per-page failures. A page with no text still counts.
2. Retain observable signals separately. Record both readers' text counts, differences, coordinates of text blocks, image placements and table proposals, and counts of vector marks. Report image regions without intersecting native text. No confidence score or minimum text threshold. No filename, issuer, date, language, currency, event or topic logic. Respect application input size and page limits.
3. Use independent, generated controls for blank, image-only, native text, mixed, vector-only, rotated and ruled pages. Include reader failures. Vary vocabulary, page order and filenames. Require page identity, valid geometry, explicit missing observations and no document content in the report.
4. Use untouched PDFs outside the archived corpus after freezing the implementation. Check page counts and selected visual features against an independent renderer. Mark the samples as used. Reserve future blind files for separate evaluation.
5. No automatic integration of readers into the review path. Unknown observations stay unknown. Table proposals and absence of a text layer do not prove semantic structure, completeness or a need for OCR.
