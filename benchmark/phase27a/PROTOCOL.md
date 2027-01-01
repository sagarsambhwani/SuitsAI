# Phase 27A | Candidate coverage

Replay all twelve frozen Phase 26L synthetic examples plus eight new development controls. Each outer entry in controls.json contains page texts and expected action anchors. Create one digital PDF per example. Preserve the original page breaks. The second page of the split example contains the condition and exception.

Run the unchanged review ingestion, passage generator and obligation filter, with no model. Check each action separately for a literal source occurrence in its page, any passage and any candidate, using page-relative offsets. Check whether a single window preserves the entire example including qualifications. Report the first stage losing full context. Count negative examples forwarded separately. A candidate containing two actions does not prove either duty was extracted. No claims about real PDF layouts, generalization or verdict accuracy.
