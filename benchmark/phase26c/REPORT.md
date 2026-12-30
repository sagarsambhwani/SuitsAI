# Phase 26C · Can better grouping and separate questions recover context?

**Paragraph inputs improved exact evidence text from 4/8 to 6/8, while complete results fell from 3/8 to 1/8 or 2/8.** Keep the existing application unchanged. These eight cases do not support replacing the line approach or tripling requests.

| Qwen3.8 27B approach | Exact evidence text | Exact evidence paragraphs | Exact condition sets | Exact exception sets | All three sets correct |
|---|---:|---:|---:|---:|---:|
| Physical lines, one request | 4/8 | 5/8 | 3/8 | 8/8 | 3/8 |
| Paragraphs, one request | 6/8 | 6/8 | 1/8 | 6/8 | 1/8 |
| Paragraphs, three requests | 6/8 | 6/8 | 3/8 | 6/8 | 2/8 |
| Highlighted paragraph alone | 4/8 | 4/8 | 3/8 | 4/8 | 2/8 |
| Entire window | 0/8 | 0/8 | 3/8 | 4/8 | 0/8 |

**Why the columns differ.** The complete score checks paragraph identity for all three roles. Touching a paragraph with one selected line earns that paragraph credit. The exact text column requires all original evidence lines and no others. P07 earned full paragraph credit from the line prompt despite returning only two lines of a five-line paragraph. Some extra lines contain unrelated material. This is one reason to review the labeling unit before changing any model.

### The main error was adding conditions

| Approach | Condition paragraphs found | Extra conditions | Positive condition cases fully right | Extra exceptions | Required evidence paragraphs missed / extra |
|---|---:|---:|---:|---:|---:|
| Lines | 6/7 | 9 | 2/5 | 0 | 0 / 6 |
| Paragraphs | 5/7 | 9 | 1/5 | 5 | 0 / 5 |
| Separate | 7/7 | 10 | 3/5 | 5 | 1 / 4 |

All three approaches captured the four reference exception paragraphs in the four positive cases. Both paragraph approaches also marked five paragraphs as exceptions in negative cases. The separate approach found all seven condition paragraphs, but only seven of its seventeen condition selections matched the original labels. Neither paragraph approach improved full matches over the highlighted-paragraph control. No Qwen answer had an invalid schema or a nonexistent ID.

### Case review

Cells list which paragraph sets differed from the original reference. A check means all three matched.

| Case | Focus | Lines | Paragraphs | Separate |
|---|---|---|---|---|
| P01 | RBI · indirect acquisition | Evidence, conditions | Conditions, exceptions | Conditions, exceptions |
| P02 | IDFC FIRST · leap year | ✓ | Conditions | Conditions |
| P03 | RBI · customer contact hours | ✓ | ✓ | ✓ |
| P04 | RBI · committee quorum | Conditions | Conditions | Conditions |
| P05 | IDFC FIRST · early closure | Evidence, conditions | Evidence, conditions | Evidence |
| P06 | RBI · minimum ticket size | Conditions | Conditions | Conditions |
| P07 | HDFC · updating tax information | ✓ | Conditions | ✓ |
| P08 | RBI · auditor ethics | Evidence, conditions | Evidence, conditions, exceptions | Evidence, conditions, exceptions |

### Sensitivity and cost

- Removing the reused P04 window left 3/7, 1/7 and 2/7 full matches respectively. Across the six cases with a second reference, the original labels gave 2/6, 1/6 and 2/6. The model reviewer gave 1/6, 0/6 and 1/6. On the two cases with unanimous labels the results were 1/2, 0/2 and 1/2.
- All 40 scored requests completed. Median summed client request time per case was 0.46 s for lines, 0.35 s for paragraphs and 1.71 s for separate questions. Counts were 4,484, 3,850 and 8,964 input plus output tokens respectively. These are one-pass observations including network time and excluding the 6.5-second rate-limit spacing. No speed advantage is established.
- The combined document and Phase 25–26 suites passed 176 tests. One existing configuration warning concerned `asyncio_mode`. The tests check the software and scoring.

### Next experiment

Have independent reviewers mark the exact words that activate a duty, relax it or merely specify its content. Record acceptable alternatives and resolve disagreements before testing fresh cases. Require each proposed role to cite those words within the selected paragraph. Include cases with competing internal numbers and cases without any trigger. Measure false additions and missed qualifiers separately. A complete paragraph can still cover more than one duty.

## How to interpret this trial

The question was whether grouping the same text differently or asking one question at a time improves selection. The model already knew the focus and saw a short relevant window. This cannot establish whether an application could find all obligations, infer paragraph boundaries, follow references on another page, decide legal applicability or compare policies end to end.

- The [protocol](PROTOCOL.md) was committed at `e1a2b0d`. Commit `e751576` fixed the seven source hashes, [eight windows and labels](cases.json) and all [48 request hashes](requests.json) before the first call. The PDF page, nonblank line range, inclusive paragraph ends and short focus reconstruct each window. The original PDFs and extracted bodies remain local. Only the public excerpts, task and response schema went to Groq.
- Five RBI documents and two bank documents supplied the examples. Two cases came from the same IDFC FIRST Bank terms. HDFC's example came from a deposit application form. These are related samples. The [acquisition record](sources.json) preserves failures, duplicates and unused candidates. No file hash matched the historical pool. A later [text reuse check](overlap.json) found the entire P04 passage in one of 210 prior PDFs after normalizing case, spacing and Unicode. Forty older PDFs had no extractable text. We retained P04 and separately report the other seven. Absence of an exact match cannot prove novelty.
- Qwen3.8 27B received identical source words and focus in each arm. The line arm used the previous request builder. For paragraph arms, the curator grouped consecutive physical lines into whole paragraphs or list items before inference. We adapted the instructions for those units. The separate arm asked three independent questions without sharing answers or enforcing consistency. Model, temperature, seed, reasoning setting and per-call budget stayed fixed. The order rotated across cases. Each scored question had one attempt.
- The primary score requires exact agreement on the **set of paragraphs** for evidence, conditions and exceptions, including empty sets. A paragraph can have multiple roles. For the line arm, touching one line earns credit for the entire paragraph in that role. The full-text check separately requires every original evidence line without extras, before any such expansion. The controls select the highlighted paragraph or all paragraphs, with no role predictions. Scoring is coarser than [Phase 26B](../phase26groq/REPORT.md), so compare arms here rather than comparing across trials.
- The first reference is a single curator's interpretation. A separate GPT-OSS 120B model received the same paragraph task without the reference labels or Qwen responses. This is a sensitivity check. A model can misread a document's internal numbering, and two models can share errors. No legal expert reviewed the cases.

### Review exceptions and reproducibility

All eight second-model attempts preceded the scored calls. The Qwen-specific response checker discarded the first review (P01) despite HTTP 200. After a synthetic check, commit `8666cb8` corrected the identity check. The second review (P02) returned HTTP 400. Its cause is unknown. Commit `cbd2cc5` allowed continuation after unavailable reviews. Both attempts remain in the log. Neither was repeated. The request hashes were unchanged.

The model reviewer exactly agreed on P04 and P07. On P03 it picked position 4 instead of position 5, where the document itself displays item “(4)”. On P05 it missed the exception label. On P06 it selected an extra paragraph and a different trigger. On P08 it chose neighboring text. Both sets of labels remain available. The two unanimous cases include the previously seen P04.

[Responses and request timing](responses.jsonl) · [Results including both reference sets](results.json) · [Hosted adapter](run.py) · [Recount](audit.py)

```powershell
python -m benchmark.phase26c.audit
python -m pytest -q benchmark/phase26c
python -m benchmark.phase26c.audit --pdfs downloads
python -m benchmark.phase26c.run downloads
```

The first two commands operate on the committed records. The last two require the seven original files named by source ID and verify the frozen inputs offline. The overlap check takes that folder followed by the Phase 23, 25B, 25B.1, 25C, 25D, 25E, 26 and 26B download folders. The runner requires an explicit `--send` with a new path to contact the provider. A future trial should use new document families and independent human labels.
