# Phase 25A · What is present on a page?

**Keep the inspector offline.** It recorded all 1,229 pages of 68 previously tested PDFs, including 92 image-bearing pages where neither reader returned nonspace text. The review app still rejects seven of these files. No OCR, reconstruction or policy judgment ran.

[Protocol](PROTOCOL.md) · [Inspector and schema](../../services/inspection/README.md) · [Known outcomes](regression.jsonl) · [New sources](transfer.json) · [New outcomes](transfer.jsonl)

## Known inputs

| Observation | Pages |
|---|---:|
| Inventory returned with both readers | 1,229 |
| At least one image placement | 938 |
| At least one image with no intersecting text line | 857 |
| Image present and no nonspace text from either reader | 92 |
| At least one proposed table | 357 |
| Different nonspace character sequences | 54 |

Categories overlap. The 357 possible table pages span 47 documents. No independent table labels were assigned. An image without text overlap can be artwork or a logo. **Do not send all 857 pages to OCR on that basis.** Similarly, agreement between readers cannot establish complete capture.

The 92 pages occur in the same seven documents rejected during Phase 24. Six files had no readable text on any page. The seventh had 24 such pages out of 43. The inspector retains observations from its other 19 pages. This is the practical benefit of page-level reporting. Neither the underlying bytes nor the application decision was changed.

No probe threw a recorded exception on the known inputs. The readers emitted duplicate PDF metadata key and stitching-function syntax warnings. Console warnings can occur even when an observation returns. Treat these results as measurements of parser behavior.

## Independent layout exercise

The implementation was frozen at `6154224`. The 68 earlier files are regression cases. Six additional files were disjoint from those files and the earlier 115-file inventory by SHA-256. Poppler supplied page counts and first-page images. The coding assistant recorded seven positive feature checks from those renderings before running the inspector, plus two expected file rejections, in [the frozen expectations](expected.json). See [first-page observations](observations.json).

| External control | Outcome |
|---|---|
| IRS form | 6 pages. Text and vector marks present on page 1. |
| NASA illustrated sheet | 2 pages. Text and an image present on page 1. |
| Archives transcription guide | 10 pages. Text and an image present on page 1. |
| Archives scan | 7 pages. Image present on page 1. Every page yielded zero nonspace characters in pypdf and 80 in PyMuPDF in this run. |
| Two additional archive files | 14,248,650 and 24,051,924 bytes. Both rejected by the existing 8 MB ceiling. Their 372 pages are excluded from the 25 measured external pages. |

The four eligible files matched all four independent page counts and seven expected features. These checks do not estimate false positives, text recall or compliance accuracy. They were visually selected by the coding assistant, without independent human adjudication. Retire the six files from blind use. The scan illustrates why the presence of some text cannot prove an entire page was captured.

## Safeguards and reproduction

The inspector uses no institution identifiers, regulatory vocabulary, source ID switches, learned classifier, tuned text-density cutoff or routing rule. PyMuPDF's built-in table detector has its own heuristics. All table outputs remain proposals. Test OCR and layout alternatives separately on independently reviewed regions in Phase 25B. Include text overlays, scans, decorative images, forms and tables with no borders.

Python 3.12.13, pypdf 6.14.2, PyMuPDF 1.28.2, pytest 9.2.0. The selected 16 synthetic controls and six existing document tests passed. Pytest warned about the missing async plugin in this isolated environment. The selected tests are synchronous. No full application certification was attempted.

From the repository root in an environment with the inspector dependencies, run `python -m benchmark.phase25a.audit` to check archived counts and identifiers. It reads the [pinned Phase 24 commit](https://github.com/sagarsambhwani/SuitsAI/tree/71a1087254388bfe96de8cc2765d324e35815971/benchmark/phase24) from local Git history. Fetch that branch if the commit is missing.

For replay, place the original files in an ignored directory as `<id>.pdf` using the three manifests. Keep original document hashes. Use unused output paths. Set `$prior` to the Phase 24 benchmark directory. The existing application document tests also need the four original named fixtures in `downloads/` and review dependencies.

```powershell
python -m pytest -q benchmark/phase25a/test_inspection.py checks/test_documents.py
python -m benchmark.phase25a.batch downloads/docs downloads/known.jsonl "$prior/sources.json" "$prior/fresh.json"
python -m benchmark.phase25a.batch downloads/docs downloads/new.jsonl benchmark/phase25a/transfer.json
python -m benchmark.phase25a.audit --transfer downloads/docs
```

Use `python -m services.inspection input.pdf downloads/inventory.json` for a detailed local report. Committed results contain counts, file hashes and page references. PDFs and page text remain outside the repository.
