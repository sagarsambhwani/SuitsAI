# Phase 26 · Can a reviewer receive a verified excerpt?

**Keep the experiment optional.** The new check delivered one exact excerpt from an earlier document and none from four new PDFs. Even the successful excerpt ended mid-sentence. The trial gives no basis for automating a compliance decision.

[Protocol](PROTOCOL.md) · [Selection and source URLs](sources.json) · [Visual checks](labels.json) · [Exposure](overlap.json) · [Paired results](results.json) · [Previous evaluation](../phase25e/REPORT.md)

## What happened

| Check | Four fresh PDFs | Six earlier PDFs |
|---|---:|---:|
| Pages processed by all three readers | 5/5 | 23/23 |
| Visually selected excerpts | 8 | 18 |
| Exact, unique native text reproduced from original bytes | 8 | 16 |
| Misses due to spacing | 0 | 2 |
| Absent or repeated native matches | 0 | 0 |
| Both other readers also located the exact excerpt | 7 | 10 |
| Original page-wide check delivered | 0 | 0 |
| New check delivered | **0** | **1** |
| New check held after reproduction | 8 | 15 |
| One-character substitutions rejected | 8/8 | 16/16 |

Each delivery required the existing application's in-memory Citation.verify to succeed. The two older table relationships also reproduced, separately from these counts. Both remained ineligible for a single citation. All six prior baseline results matched their archives. The three readers returned text for all pages, with no page-count discrepancies or inventory deltas. These checks cannot detect every omission in a PDF.

### Read the successful example in context

On [Dhanlaxmi Bank's Customer Rights Policy, page 8](https://www.dhan.bank.in/pdf/Customer-Rights-Policy-2025-ver9.0.pdf#page=8), the existing test selected **“Cancel any charge that has been applied wrongly”**. The source continues **“and by mistake.”** This was the original test boundary. The verifier delivered exactly what was requested. A visual check of the full page confirmed the missing ending and the introductory line identifying the bank as the actor. The two original warnings concerned Docling alignment and incomplete page coverage. They remained visible as advisories, while both supporting fragments and the section heading could be located. Exact matching alone cannot establish whether an excerpt conveys a whole duty.

### Why the fresh checks stopped

| Source | Checks | Evidence that needs review |
|---|---|---|
| RBI 13685, deposit interest | Tenor, commencement | One supporting fragment could not be located reliably. The other quote depended on an unmatched amendment heading. |
| RBI 13651, financial statements | Deletion, effective date | Both quotes had support. The heading failed to align and amendment language requires interpretation. |
| IDBI, penal charges | Start date, capitalization | The parser treated a final line of five asterisks as an unresolved note. The page also has a genuine terms notice. The capitalization quote contains a negation. |
| Union Bank, penal charges | Rate cap, export exclusion | The heading was ambiguous. Both selections had qualifying language in context. |

Six of eight fresh selections triggered a context check and five had an unverified heading. The counts overlap. No excerpt was cleared by ignoring an unresolved note. A purely keyword-based scope check also holds some ordinary references to amendments. The experiment does not establish which holds a reviewer would release.

## Design and limits

- The [opt-in verifier](../../services/citations/scope.py) runs after 25D source replay. It checks a single pypdf span, locates it in PyMuPDF and Docling, follows existing section, table and note links, and records remaining holds and advisories. It retains the page-wide result. Reader agreement can share underlying PDF errors. Adjacent-line checks cannot resolve every cross-reference or exception.
- Commit `e89ecce` fixed the protocol, `2077e11` froze the verifier and `8b0628a` fixed the new selection and labels before scoring. Two shortest available unseen documents per group were selected from eight RBI and four bank URLs. Two bank URLs returned non-PDF responses. The two bank documents concern charges and the RBI notices concern other topics. This tests ingestion and citation handling, without a policy-to-regulation comparison.
- I transcribed two checks per document from first-page Poppler renders. Poppler reported missing display fonts. These are visual spot checks without independent expert labels. All pages were processed. Docling OCR was disabled. This trial does not measure scanned pages, complete obligation recall, legal applicability or automatic retrieval. The evaluator supplies the target page and phrase.
- Against 190 earlier file hashes including unused 25E downloads, no selected file or normalized extractable page repeated. One effective-date phrase appeared in one earlier file. Forty prior files had no extractable text, and MuPDF emitted rendering warnings on some earlier material. The overlap check cannot rule out further reuse.
- All 19 constructed tests passed. Three positive cases cleared. Zero of the 16 negative test cases failed their specified rejection or hold assertions. Some tests contain multiple variants. These tests use controlled layout output. The real trial separately rejected 24 of 24 altered excerpts. Neither check estimates real-world false clearance.
- The combined Phase 25, Phase 26 and document test run passed 138 tests with one configuration warning about `asyncio_mode`. No labels, verification thresholds or rules were tuned after seeing results. No database rows, app defaults or demo behavior changed.

## Reproduce

Use the [25B offline environment](../phase25b/REPORT.md) with [25D review dependencies](../phase25d/REPORT.md). The first command recounts committed results. For a full run, supply the six original PDFs and their preserved `trial/<id>/` snapshots in the old directory, and the four selected PDFs named `<id>.pdf` in the fresh directory. Use a new private output directory. All input bytes must match their manifests.

```powershell
python -m benchmark.phase26.audit
python -m pytest -q benchmark/phase26
$env:HF_HUB_OFFLINE = '1'
python -m benchmark.phase25e.audit --trial downloads/old/trial
python -m benchmark.phase26.run downloads/old downloads/fresh downloads/replay
python -m benchmark.phase26.audit --trial downloads/replay
python -m benchmark.phase26.overlap downloads/fresh $docs23 $docs25b $inputs25c $fixtures25b $root25b1 $cases25b1 $root25e
python -m services.citations verify source.pdf index.json request.json output.json --replay-models --evidence-scope
```

The overlap command takes the six directories from the 25E exposure check followed by the 25E download folder including unused candidates. The CLI writes the evidence trace even for held quotes and returns exit code 1 on a hold. Omitting `--evidence-scope` retains the default behavior.

## Recommended next experiment

Keep the exact highlight and attach the complete sentence or list item, its introductory clause and any linked qualifications for review. Test those boundaries on fresh, independently labeled material. Include genuine footnotes and decorative marks, repeated headings and clauses split across pages. Measure missing conditions and unnecessary holds separately before changing the default.
