# Phase 26U | Can the model distinguish who must do what?

Compare the unchanged 26T subject-check prompt against that same prompt plus a single actor and action instruction. Retain the same output schema, one call per question per arm, temperature zero, seed 26 and 300 output tokens. Alternate order by question. Both models see only a rule summary, topic and passage. No reference labels or source identifiers. No answer retries, prompting changes after seeing results or runtime changes.

Four excerpts from public disclosures, six fictional controls. Section references and provisional author labels are frozen before inference. Compare the stated point under the given assumptions only. No legal applicability determination. US-style spelling normalized in rule summaries. Cases 1, 4, 7 and 8 lack evidence of the specified action. Cases 2, 6 and 10 contain direct conflicts. Cases 3, 5 and 9 agree on the specified time limit. The same two rules recur. All direct conflicts are synthetic.

Primary outcome is fewer false alignments on insufficient cases, with no new false gaps, missed conflicts, or lost correct decisions with verified spans. Record switches, deferrals, invalid outputs and results by source type. Use the unchanged 26T evidence checks. Verify outcomes, not internal reasoning. No promotion from a single small trial.
