# Phase 26J · Which safeguards should change?

**Keep the live checks unchanged.** Removing both qualification checks produced 20 findings aligned with provisional references and 49 unsupported or incorrect gap flags. The opportunity is to verify that the same action and its conditions are present on both sides before comparing a deadline or level of obligation.

[Protocol](PROTOCOL.md) · [Input relations](predictions.json) · [Recorded predicates](traces.json) · [Every setting](results.json) · [Simulator](engine.py)

## Replaying the original work

Eight models saw the same 14 first-choice inputs. There are 112 paired decisions across just 14 cases, including synthetic deadline changes and missing-evidence controls. Exclude the eight direct-evidence diagnostics. The 26H labels are provisional. A wrong gap here includes an assertion without adequate evidence. A correct match covers the tested point only. A deferred answer is never counted as a decisive finding.

| Experiment | Correct matches | Correct gaps | Wrong matches | Wrong or unsupported gaps | Deferred |
|---|---:|---:|---:|---:|---:|
| Current workflow | 0 | 0 | 0 | 0 | 112 |
| Remove early qualification check | 0 | 0 | 0 | 0 | 112 |
| Remove later scope check | 2 | 8 | 0 | 13 | 89 |
| Remove both | 2 | 18 | 0 | 49 | 43 |
| Both removed, also omit mandatory vs discretionary comparison | 6 | 18 | 0 | 15 | 73 |
| Both removed, also omit numeric comparison | 2 | 13 | 0 | 49 | 48 |
| Both removed, also omit comparable-bound requirement | 9 | 18 | 2 | 49 | 34 |
| Model verdicts alone | 18 | 8 | 3 | 15 | 68 |

Only the later scope check changed final outcomes when removed individually. Inactive or masked checks cannot be judged unnecessary. The pair plus modality setting still produced 15 wrong flags, including six on the four missing-evidence inputs. It was inspected on the same data and is unsuitable for promotion. The numeric rule contributed five additional correct gap flags under the paired removal, all on one synthetic case. Repeating a comparison across models can multiply a deterministic outcome by eight.

## How the checks interact

- **Before comparison.** [Scope matching](../../services/review/scope.py) looks for multiple or different events, qualifications, different triggers, disjoint recognized actions and absent subject overlap. The qualification check stopped eight cases (64 decisions). It treats asterisks as possible references. In cases 2 and 10 a line of asterisks at the end of the policy fired it.
- **After comparison.** [Assessment](../../services/review/compare.py) first requires nonempty inputs. Its scope pattern matched all 14 pairs, including six cases (48 decisions) that reached it. In cases 1 and 9 the phrase “if any” in the rule prevents comparison of both the original deadline and the deliberately weakened one. Removing the early check alone therefore changes no outcome.
- **Mandatory vs discretionary terms.** A mandate on the rule side and any weak term on the policy side can generate a gap, even with an unknown model opinion. In the controlled example, permitting the customer to choose email changes no reply deadline. The policy-wide comparison treats that permission as weakening the requirement. In the archived pairs the two-check removal overrode 34 unknown inputs.
- **Numeric checks.** The code compares recognized units and directions, tries to associate repeated rule bounds with a sentence and defers unresolved multiple bounds. A gap can be returned before that ambiguity check. In the synthetic unrelated-deadline case the enabled workflow flags a 14-day address change against a 7-day complaint response for all three opinions. The shared word “provider” is insufficient evidence of a common action.
- **Model and verification.** A model conflict becomes a possible gap only if earlier checks allow it. An affirmative model answer needs corresponding, unambiguous bounds. Unknown is otherwise deferred. Source identity, coordinate validation, schema validation and human sign-off were never disabled. This replay covers the decision layer, not PDF extraction or reviewer sign-off.

## Transfer and limitations

The [historical FCA instrument, page 105](https://www.handbook.fca.org.uk/instrument/2017/FCA_2017_54.pdf) and three new [bank leaflets](sources.json) were checked by hash. The chosen passages did not establish every element of the full procedure, including the exceptional holding response. Unknown is the predeclared textual reference. The current logic deferred all nine injected opinions. Removing both checks produced five unsupported assertions. Removing the modality comparison as well still produced three. This tests sensitivity to assumed opinions, with **no new model inference and no conclusion about any bank's compliance**.

The [16 synthetic controls](probes.json) exercise each possible opinion, making 48 simulations. The current checks produced seven wrong or unsupported decisions. Removing both checks produced 16. Simulations are never pooled with archived responses. None of these tests is an independent legal evaluation. The frozen scope of each question matters. For example, the transfer labels test time intervals even where words like “should” raise a separate question about obligation strength.

## Next isolated experiment

Build a read-only trace that points to the actor, required action, trigger, exception and comparable quantities in each source. Distinguish an unresolved condition from a marker in neighboring text. Keep deferral when the shared action or applicability is unresolved. Evaluate on new, independently labeled pairs including equivalent wording, missing events and plausible distractors. Report retained correct findings, unsupported gaps and wrong matches per distinct case before considering a live change.

## Verification

The simulator agreed with the original evaluation function on all three possible relations for each archived case, fresh leaflet and control. A separate test covers 225 combinations of example texts. Full source replay from the 26H policy PDFs and original 26F RBI snapshot matched the lab replay. The Phase 26 suites passed 144 tests with one existing asyncio_mode configuration warning. Hidden Chrome checks verified displayed counts for 627 combinations at 390 and 1,100 pixels. The local viewer contains predicates and votes only.

Run from the checkout root. Recount and viewer generation require no model or PDF. For full verification, supply either the original 26I lab directory or the earlier policy directory and RBI PDF. Place the four additional PDFs listed in sources.json in downloads using their keys as filenames. The lab replay also verifies the eight JSONL file hashes, answer schema, case order and relations. The PDF route uses the committed relations.

```sh
python -m benchmark.phase26j.audit
python -m pytest -q benchmark/phase26j
python -m benchmark.phase26j.viewer downloads/compare.html
python -m benchmark.phase26j.audit --lab E:/VoyagerAI-Model-Lab/benchmarks/26i --pdfs downloads
python -m benchmark.phase26j.audit --originals ../VoyagerAI-phase26h/downloads ../VoyagerAI-phase26f/downloads/master.pdf --pdfs downloads
```
