# Phase 27A | What reaches the model?

The review filter can discard readable evidence before reasoning begins. This benchmark runs the existing review document functions without changing them. No inference, provider requests or product changes are involved.

## Controlled digital PDFs

The [frozen controls](PROTOCOL.md) include 12 reused and 8 new development examples. All 20 page sequences survived ingestion. Of 17 action anchors, 14 reached candidate passages and 13 retained the entire example in one window. The filter dropped a direct command, an obligation phrased with "is obliged to" and a prohibition. A page boundary split a duty from its exception. Three of four negative examples also reached candidates. Forwarding a passage is not a finding or proof of extraction.

## Additional public diagnostic

[Phase 26R](../phase26r/cases.json) supplied seven hash-checked public US PDFs, one regulator span and nine bank spans. We checked whether the full PyMuPDF reference span occurs on the same page in the review reader, then in a single passage and a single filtered candidate. Runs of whitespace are collapsed. This diagnostic applies the regulation candidate filter to both document types for comparison. It does not test policy retrieval in the app.

| First outcome | Spans |
|---|---:|
| Ingestion blocked on one Midwest PDF | 3 |
| Page text mismatch on Liberty | 1 |
| Passage boundary | 0 |
| Filter excluded the regulator, Tru and Volunteer spans | 3 |
| Retained in full | 3 |

The Phase 24 test environment lacks the optional AES reader dependency. The app also explicitly rejects encrypted PDFs. The audit records that failure without changing the environment or bypassing restrictions. The Liberty text matches when all whitespace is removed, which is recorded separately without relaxing the original check. These selected passages include distractors. They cannot estimate obligation recall on unseen documents.

## Reproduce

From the worktree root in the Phase 24 environment run:

    python -m benchmark.phase27a.audit
    python -m benchmark.phase27a.public ../VoyagerAI-phase26r/downloads
    python -m pytest -q benchmark/phase27a

See [controlled results](results.json) and [public traces](public.json). The next experiment should measure coverage and added workload when every passage is eligible and adjacent context is available. Keep these examples for regression and reserve fresh documents for evaluation.
