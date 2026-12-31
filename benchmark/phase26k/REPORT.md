# Phase 26K | Can LFM3 ground deadline comparisons?

**Keep the live workflow unchanged.** The candidate needs evidence for the responsible actor, action, time limit and context. The tested extraction configuration failed on simple clauses. Rejecting every difficult case gives reviewers little help.

[Protocol](PROTOCOL.md) | [Scores](results.json) | [Per-case traces](traces.json) | [Post-run annotations](reference.json)

## Design

The [new cases](cases.json) and provisional labels were committed before inference. They include six answerable comparisons and eight cases requiring deferral. They were written for this experiment and have no independent review. The other three sets reuse exposed examples with their original labels, some beyond this candidate's narrow scope. An archived input is one first-choice passage pair, including synthetic edits or missing evidence where applicable. No judgments about actual bank compliance follow.

One local LFM3 1.7B call per pair, 8192-token context, constrained JSON, temperature zero, seed 26. The prompt describes the fields in prose. The decoder constrains the keys but the prompt gives no worked example. Neither labels nor IDs went to the model. The live comparison function and the experimental verifier both received the same fresh relation. This changes the prompt from 26I, so the numbers cannot be attributed to a model change. All counts are per input pair. A deferral never earns a correct finding.

Each cell shows correct findings / wrong or unsupported gaps / wrong or unsupported matches / deferred.

| Group | Model | Current verifier | Candidate |
|---|---|---|---|
| 14 new contrasts | 4 / 8 / 2 / 0 | 2 / 7 / 1 / 4 | 0 / 0 / 0 / 14 |
| 16 prior controls | 4 / 6 / 0 / 6 | 2 / 3 / 0 / 11 | 0 / 0 / 0 / 16 |
| 14 archived pairs | 3 / 0 / 0 / 11 | 0 / 0 / 0 / 14 | 0 / 0 / 0 / 14 |
| 3 UK pairs | 0 / 0 / 2 / 1 | 0 / 0 / 0 / 3 | 0 / 0 / 0 / 3 |

The candidate retained zero of four correct findings. Its precision is undefined because it made no findings.

## Where evidence fails

After viewing outputs, we annotated the 28 synthetic sides for diagnosis. The actor matched 0/28 even ignoring leading "the", action 1/28, binding or discretionary verb 4/28 and deadline including "within" 2/28. Trigger matched 4/8 and exception 0/2 where present. Exact span scores can penalize alternative boundaries. For example, the first rule's actor was "release collateral" and action was "must". Those are genuine quotes assigned to incorrect roles.

Substituting hand-marked fields and alignment while retaining the model relation recovered 3/6 answerable comparisons. Supplying the reference relation too recovered 5/6. These are diagnostic substitutions with information from the answer key. The verifier still rejects the separate sentence allowing a choice of paper delivery because it cannot establish that the extra context is irrelevant.

A separate injected error exposes a second weakness. If the model falsely aligns approving applications with acknowledging them, both actions can have valid spans and still yield a false gap. The strict expected failure in test_evidence.py records this risk. A live rollout remains blocked.

## Reproduction

From the worktree root with the Phase 24 Python environment, run the commands below. The first command starts an isolated loopback llama.cpp server with the local weights and requires a fresh downloads directory or unused output filename. The second replays from the local file without launching a model. Both use the existing E-drive lab and hash-checked Phase 26J PDFs. Raw bank outputs stay local. The repository contains synthetic responses and source offsets (zero-based, exclusive end) for the other cases. The tests can recount saved traces and replay synthetic outputs without the lab.

```sh
python -m benchmark.phase26k.run
python -m benchmark.phase26k.score
python -m benchmark.phase26k.diagnostic
python -m pytest -q benchmark/phase26k
```

Next test a simpler task on fresh, independently marked clauses. Give the model numbered candidate spans and ask it to select each role or abstain. Evaluate role accuracy separately from action equivalence, with paired examples for different verbs and genuine paraphrases. Keep the original prompt as a control.
