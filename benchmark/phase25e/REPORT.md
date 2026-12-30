# 25E · Unseen banking PDF evaluation

**No sampled quotation reached the existing single-span review interface.** The verifier reproduced 16 of 18 short quotations from the original bytes. It held all 16 for review. The other two differed in whitespace from the page transcriptions. The system remains unsuitable for automatic handoff.

[Protocol](PROTOCOL.md) · [Sources and exclusions](sources.json) · [Frozen visual checks](labels.json) · [Per-document results](results.json) · [Earlier text overlap](overlap.json) · [Local alignment diagnostic](local.json)

## Where the evidence stopped

| Step | Observed | Limit |
|---|---:|---|
| Inventory and extraction | 23/23 pages | Nonblank text from each of three readers, no inspection errors or count mismatches |
| Index replay from original bytes | 6/6 PDFs | 744 fragments and four proposed tables. Repeatability alone cannot prove visual fidelity. |
| Unique native text on the labeled page | 16/18 | Two strict misses due to spacing |
| Source verification | 16/16 attempted | Each held excerpt also rejected a one-character substitution |
| Existing citation handoff | **0/18** | All reproduced excerpts had page-level blockers |
| Separately tested neighboring cells | 2/2 | Two selected pairs reproduced. Neither is eligible for the single-span API. |

The review application's in-memory document ingestion succeeded for all six PDFs. The hold happened when converting a reproduced span to the existing review Citation. The experiment created no database rows or review events.

| PDF | Pages | Exact unique pypdf quotes | Reproduced | Delivered |
|---|---:|---:|---:|---:|
| RBI 13777 · bank rate and reserve shortfalls | 1 | 2/3 | 2 | 0 |
| RBI 13740 · commercial bank amendment | 1 | 3/3 | 3 | 0 |
| RBI 13700 · small finance bank KYC amendment | 2 | 3/3 | 3 | 0 |
| Dhanlaxmi · customer rights | 9 | 2/3 | 2 | 0 |
| IndusInd · customer rights | 8 | 3/3 | 3 | 0 |
| IDBI · penal charges | 2 | 3/3 | 3 | 0 |

**Reader comparison.** PyMuPDF contained all 18 strings exactly once. Docling contained 17 exactly once and one twice. The pypdf misses were the rate change on RBI 13777 page 1 and the escalation phrase on Dhanlaxmi page 4. Both appeared when whitespace was ignored. We preserved both misses and used no substitution or fuzzy search. Table checks covered a pair of RBI rate headers and an IDBI fee row. This sample is too small to rank readers or estimate table accuracy.

## Why the handoff failed

Every held quote shared a page with unmatched fragments and incomplete coverage. The [25D verifier](../../services/citations/__init__.py) blocks a whole page if any relevant reader reports such an issue. Other overlapping reasons included ambiguous alignment (9), uncertain reading order (8), table context (5), possible table continuation (3), missing column headers (1) and an unresolved note (1). The counts overlap.

A **post-run diagnostic** found that 10 of the 16 held excerpts were inside a uniquely mapped fragment from both PyMuPDF and Docling, with the exact phrase in each fragment. Five had this support only from PyMuPDF and one had neither. This check used the original mappings and did not change any scores. Matching words do not establish that a heading, exception or footnote is irrelevant.

The next experiment should trace which warnings actually touch the quoted span or a required dependency. Keep warnings about missing or uncertain scope visible. Test for false clearance on fresh cases with a conflicting amount, nearby exception, missing header or cross-page condition as well as clean controls. Do not enable automatic delivery based on these results.

## Scope and exposure

The [RBI list](https://www.rbi.org.in/Scripts/NotificationUser.aspx) initially returned 39 PDF URLs already present in the earlier inventory. Earlier notices and public bank sites yielded 11 new PDFs. Three more requests returned a 404, a 406 or a timeout. The selection used the three shortest accessible documents per group to run two complete passes locally. This favors shorter, digitally readable documents. It excludes scan quality and long-document generalization. All 23 pages were processed. Three visual probes per document sample only part of the content.

No selected source hash matched prior inputs. A separate PyMuPDF check against 179 unique earlier PDFs found no complete normalized page matches. Forty earlier PDFs yielded no searchable text. After case folding, Unicode NFC and removing whitespace, eight phrases had appeared in earlier files. All eight reproduced and were held. Of the ten without an observed earlier match, eight reproduced and were held. Two differed in spacing. This is an exposure diagnostic and cannot establish what was in model training data.

An assistant transcribed the labels from independent Poppler renderings before product inference. Poppler warned about missing display fonts. The labels were not independently adjudicated by a human. The texts are not matched regulation and policy pairs. No legal applicability, obligation completeness, comparison accuracy, amendment correctness or bank compliance was evaluated. Retire all six documents from subsequent blind trials.

## Reproducibility and deviations

Product code remained at `f94cb5c`. The protocol and source list were frozen at `00b1b9c`, the labels at `7d44aa0` and the initial harness at `f8a94a2`. The runner stopped on the first document after storing the inspection and extraction. It treated the list of inventory deltas as a dictionary. The corrected runner resumed using those original two files at `3563147`. Their SHA-256 digests matched before and after resuming. Tests caught the same list-handling error in the separate recount, which was corrected before producing results. No product behavior, selection, labels or scoring thresholds changed. No failing extraction was retried.

The two diagnostic files were added separately from the frozen scores. The 115 selected tests passed, including normal and resumed harness runs. Pytest warned about the pre-existing asyncio setting. The selected tests were synchronous.

To replay the archived counts, run `python -m benchmark.phase25e.audit`. To repeat processing, use the [25B environment and offline model cache](../phase25b/REPORT.md) plus [25D review dependencies](../phase25d/REPORT.md). Place the six selected PDFs in a dedicated private input folder as `<id>.pdf`. Use the hashes from the source manifest, especially for IndusInd, whose filename also occurs in older fixtures. Keep raw files and local quote indexes out of Git.

```powershell
$env:HF_HUB_OFFLINE = '1'
python -m benchmark.phase25e.run downloads/inputs downloads/replay
python -m benchmark.phase25e.audit --trial downloads/replay
python -m benchmark.phase25e.local downloads/replay
python -m pytest -q benchmark/phase25e
```

The trial audit independently recounts labels from saved reader outputs, checks page status and verifies the regenerated structure against each snapshot. A full rerun also repeats the models and the source verification path. To recheck exposure, run `python -m benchmark.phase25e.overlap` with the input directory followed by the six prior PDF folders, in order from Phase 23 docs, 25B docs, 25C inputs, 25B fixture root, 25B.1 root and 25B.1 cases. Files are deduplicated by content hash.
