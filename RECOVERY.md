# SuitsAI • local evidence review

See the [product board](PRODUCT_BOARD.md) for the intended decision boundaries. For supported events, choose a suggested row above either page or select text manually. Include the event heading and all conditions. A search with no matching event is inconclusive. Check for longer, split or differently worded clauses before interpreting the result. Values shown together are observations, never proof of operational compliance.

**Experimental. Release blocked.** Use public test documents only. The new entry point runs independently of the older demo API. The legacy endpoints remain for regression testing and are not mounted here.

## Local preview

Use a clean Python 3.10 or newer virtual environment. Install requirements.txt. Start local Ollama with nomic-embed-text:latest and qwen2.5:1.5b installed. The default server port is 11434. Set REVIEW_PORT for a different loopback port.

Run `python review_local.py` in a private terminal. Open http://127.0.0.1:8020 and paste the analyst key printed for this session. With no configured keys, both keys are shown to the same operator for demonstration and all records disappear on shutdown. Do not treat this as independent staff approval.

1. Upload a searchable PDF or UTF-8 text file into each side. Choose a page and highlight the rule. Include local qualifications.
2. Find policy passages or manually select a page. Inspect the full original document for cross-references, footnotes, table columns and amendments. Select the policy text. Highlight no more than 1,400 characters per side.
3. Compare the selections. Model opinion and rule findings are distinct. Similarity ranks candidates only. A numeric match is not an overall compliance assessment.
4. Sign out and open the review using the checker key. Record a reason for accepting or rejecting a finding. A decision never publishes policy. Insufficient evidence requires rejection and a new review with better evidence.

For persistent local testing provision separate REVIEW_ANALYST and REVIEW_CHECKER keys privately before launch. Use two independent random ASCII values at least 24 characters long. The default database then becomes review.db. Configure REVIEW_DATABASE for another disposable SQLAlchemy async database. Data including source bytes is stored unencrypted. The event sequence prevents duplicate decisions but does not provide tamper-proof storage.

## Validation

Run `python -m benchmark.smoke` for a local-model API test with a temporary database. See [the first results](benchmark/FIRST_RUN.md) and [benchmark instructions](benchmark/README.md). Prepopulate downloads/ using [the source list](evidence/README.md). Run `python -m pytest tests checks` against disposable data. The old tests still exercise the old integration dependencies.

## Limits

This is a local, single-workspace review tool. No bank deployment, SSO, production isolation, OCR or automatic publishing. An 8 MB upload limit, 200 PDF page limit, 500,000 character limit, serialized model calls and basic host checks limit exposure, but PDF parsing is not sandboxed. No automatic interpretation of cross-page tables, amendment history or exceptions. Human inspection remains essential. Review only trusted PDFs. The legacy README describes the old architecture.
