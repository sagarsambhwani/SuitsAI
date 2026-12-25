# Static review workspace

Serve the demo directory over HTTP. Run `python -m http.server 17482 --bind 127.0.0.1 --directory demo` and open http://127.0.0.1:17482/. With Chrome and playwright-core available, run `node checks/demo.cjs`. Pass a hosted URL to test an existing deployment.

The browser fetches analysis.json. Version 1 uses a document catalog keyed by ID and a list of findings keyed by source and bank IDs. Only archived pairs are selectable for replay. A future provider can replace loadArchive with a service returning the same schema. Never embed a provider key in the static application.

Regenerate with `python -m benchmark.export_demo` from the repository root using the eight verified PDFs in downloads. The exporter selects the ATM LFM challenge for controls and synthetic mutations, the scoped retrieval run for provisional credit, and the US prior arm for four original cases. The earlier scoped ATM run abstained on both banks. The selected LFM challenge instead matched limits for Union. Neither establishes compliance. This is a curated review walkthrough, not a performance report. See the original benchmark files for all failures.

PDF text is whitespace-normalized. Reference numbers, titles, suggested actions and summary language are editorial. Numeric charts describe the selected ATM clauses. PDF links point to publishers whose files may change. The public archive contains no full PDFs or private notes. Only review the files under demo when deploying the static branch.
