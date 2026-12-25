# Recovery acceptance criteria

The strict commit 0ca9166 is the baseline. Inputs, source links, hashes, six labelled mutations and observations are frozen in evidence/ and strict_probe.py. Download the four snapshots into downloads/ and run python -m benchmark.freeze. A revision mismatch invalidates comparisons.

* Preserve the five page anchors and their local context. A hit alone does not establish coverage.
* Evaluate all six controls plus separately held-out cases. Report true and false positives, true and false negatives and abstentions. Abstention never counts as a correct match.
* Exercise all four bank/circular combinations through the real service, record provider failures separately and inspect the evidence for each. No simulated model result counts.
* Block release on a known missed violation, wrong source attribution, unresolved test failure, missing live dependency or untested approval boundary. No automatic publication. Scope a matching judgment to the supported clause, never the institution.
* Keep development controls separate from held-out documents. Record sample size and limitations.
