# Phase 25D · Citation replay

Verify a proposed quotation against a trusted PDF and its [25C structure index](../structure/README.md). Run locally on trusted files. Quotes, requests, results and indexes contain source text and should stay outside Git. No calls are made to the application, database or reasoning model.

## Try a single quote

From the repository root, use the Phase 25B environment. The following example expects a digital PDF with text on page 1 and a private `downloads` directory. All output paths must be new.

```powershell
python -m services.extraction input.pdf downloads/read.json
python -m services.structure downloads/read.json downloads/index.json
python -m services.citations make downloads/index.json downloads/request.json 1:pypdf:0
python -m services.citations verify input.pdf downloads/index.json downloads/request.json downloads/result.json
```

Add `--interval START END` to `make` for a smaller selection. Use zero-based Unicode offsets in the reader's page text, end exclusive. The CLI never searches elsewhere or trims the quote. If the index includes Docling or RapidOCR, use the original cached models, set `$env:HF_HUB_OFFLINE = '1'` and explicitly enable `--replay-models` on `verify`.

| Verify exit | Meaning |
|---|---|
| 0 | Reproduced without detected blockers. The target review document still needs verification. |
| 1 | Reproduced with blockers. Read the saved reasons. This includes the native-only example above because it lacks a layout reader. |
| 2 | Invalid request, changed evidence, unavailable replay or file error. No verified result was produced. |

## Relationships

Use `make ... FIRST SECOND --relation neighbors` with actual fragment IDs from the same index for an ordered pair of consecutive nonempty cells in a nonconflicting row. Other two-fragment relations are `header` (header then cell), `note` (reference then definition) and `section` (heading then member). They require full fragments and a matching 25C link. For separate passages use `context`, which keeps multiple spans in page order without asserting any semantic relationship. Within one page they must use one reader and increasing, nonoverlapping offsets. Fragment IDs cannot repeat. No fragments are stitched into a quotation.

## Python API

```python
from services.citations import Verifier, propose, verify_pair

request = propose(index, [("1:pypdf:0", start, end)])
verifier = Verifier(raw_pdf_bytes, index, replay_models=True)
result = verifier.verify_bundle(request)
if not result["blockers"]:
    citation = verifier.as_citation(request, document)
```

Use `verify_pair(rule_verifier, rule_request, policy_verifier, policy_request)` with independently chosen source documents. It checks the two sides separately and rejects identical source hashes. A caller must check both sets of blockers. Source assignment and applicability remain the caller's responsibility.

Each verifier regenerates the selected readers, pages and graph once, then checks the complete index digest. The request is rebuilt from the recovered text, including all offsets, metadata and directional links. Input bytes must have the expected digest. Exact replay may fail after reader changes or even small differences in model output. The digest establishes consistency with the supplied source. It does not authenticate a publisher or demonstrate that a proposal includes all relevant context.

Only a single pypdf span of at most 1,400 characters can enter the existing `Citation` type. The selected page needs successful pypdf, PyMuPDF and Docling observations, no relevant review items, no table or note dependencies and no global reader or coverage blockers. Even an unrelated table on that page can put the quotation on hold. The bridge calls the existing `Citation.verify` on an explicit target document. It creates no review events. A reproduced quote can still be incomplete or misleading. [Audit and limits](../../benchmark/phase25d/REPORT.md).
