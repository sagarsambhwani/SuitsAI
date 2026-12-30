# Phase 25D · Citation integrity audit

**The verifier reproduced 1,200 sampled native quotations and rejected 2,400 altered requests.** Every native-only sample remained on hold for the review application because the original extraction lacked layout evidence. Only a separate generated control tested successful handoff through the actual layout model and review citation class.

[Protocol](PROTOCOL.md) · [Verifier and CLI](../../services/citations/README.md) · [Native observations](native.jsonl) · [Model checks](models.json) · [Handoff](bridge.json)

## Replay on prior documents

| Observation | Count |
|---|---:|
| Source files from 25B | 79 |
| Same size-limit rejections | 3 |
| Eligible indexes reproduced from original bytes | 76 / 76 |
| Pages in eligible files | 1,394 |
| Blank pypdf pages with no quote available | 194 |
| Original excerpts reproduced | 1,200 / 1,200 |
| Changed first character rejected | 1,200 / 1,200 |
| Shifted interval rejected | 1,200 / 1,200 |
| Eligible for single-quotation handoff in this native-only run | 0 / 1,200 |

The [25B manifest](../phase25b/manifest.json) and [archived page outcomes](../phase25b/native.jsonl) fixed the denominator. Every nonblank pypdf page contributed at most 160 characters starting at its first nonspace character. Shift controls moved both endpoints one character forward while preserving the proposed text. Of these, 1,189 failed the exact comparison and 11 ran outside the source fragment. Each test concerns one sample per page. No extraction was attempted on a different reader to rescue a blank pypdf quote.

The absence of Docling blocked every native-only excerpt. Additional overlapping holds included incomplete native character coverage on 523 pages, ambiguous alignment on 511, unresolved order on 453 and unmatched fragments on 45. These holds deliberately apply at page scope. They do not mean each particular quote was wrong. How often real policy quotations with complete layout data can pass the bridge remains unmeasured.

## Additional checks

* The original first EU and US [25C](../phase25c/manifest.json) indexes reproduced after Docling replay. Both selected neighboring-cell links reproduced. Both proposed cross-row links were rejected. Reproducing the same parser output cannot establish that the parser originally identified the right row.
* RapidOCR reproduced the first [25B.1](../phase25b1/cases.json) receipt observation. It remained subject to visual review and could not become a native quotation.
* A separate single-page ReportLab control passed with the real Docling reader. The verifier returned a Citation and rechecked the target PDF using the existing review implementation. This was an in-memory test. No app records were created.
* The combined suite passed 104 tests including 31 new controls. The unit tests use constructed layouts for precise relationship checks. The existing pytest configuration produced one warning about the unavailable asyncio setting. All selected tests were synchronous.

## Scope and reproduction

This is a replay and corruption test on previously exposed documents. It does not measure unseen document accuracy, semantic support, missing exceptions, publisher authenticity or legal compliance. An exact quotation can be irrelevant to the claim. A repeated text at a different valid location can also be a valid literal quote. The future blind set was not used.

Run `python -m benchmark.phase25d.audit` to check the committed observations and control outcomes. This rechecks the counts only. To regenerate them use the Phase 25B Python environment, the same offline caches as [25B](../phase25b/REPORT.md) and [25C](../phase25c/REPORT.md), and ReportLab 5.2.0. The bridge imports the existing review dependencies. The following variables refer to private artifact directories preserved from earlier runs.

```powershell
$env:HF_HUB_OFFLINE = '1'
python -m benchmark.phase25d.audit --raw $phase25bDownloads
python -m benchmark.phase25d.models $phase25cDownloads $phase25b1Downloads
python -m benchmark.phase25d.bridge
python -m pytest -q benchmark/phase25d
```

The native runner expects `docs/` and `runs/native/`. Layout replay uses `inputs/` and `readers/`. OCR replay uses `cases/` and `first/`. For the full suite include the four prior Phase 25 benchmark directories and `checks/test_documents.py` with the legacy fixtures and 25B.1 scoring dependencies. No production code or benchmark labels were changed.
