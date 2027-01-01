# Phase 27B | Automatic passage coverage

Freeze this protocol and selector before sourcing the evaluation PDFs. No model calls or production changes. Phase 27A tested documents.obligations, a candidate generator outside the live app's analyst-selected review and scope.candidates search. This is a test of a possible automatic input path.

Compare three arms on identical ingested text.
1. The 27A keyword and quantity filter.
2. Every documents.passages window without filtering.
3. The same windows plus one separate two-part context per consecutive page pair. Split the existing maximum window size (960 characters) evenly across the two sides. Preserve distinct page numbers and offsets. Association is unknown. Never turn a pair into a single citation or infer a shared obligation.

Use the old synthetic PDFs for regression only. Seek at least four new public PDFs across issuers including a regulator and a bank, across at least two jurisdictions. Exclude prior PDF hashes and previously recorded URLs. Freeze source hashes before scoring. Keep failed ingests visible. No selection by outcome or adjustment to these cases.

Independent PyMuPDF text blocks of 60-420 normalized characters on every page are probes. Collapse whitespace and require a unique occurrence on the same ingested page. Report mismatches, duplicates and failures separately. For each adjacent page pair also probe the last and first 160 normalized characters (or the whole shorter page), anchored to the respective edges. Count a hit only within a single candidate, with both parts for boundary probes. These are physical text checks, not labelled obligations. Compare volume in candidates and characters including overlap, not inferred model calls. Report original control negatives and retained action/context separately. No adoption based on this alone.
