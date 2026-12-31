# Phase 26O | Discovery from source text alone

Groq matched nine whole passages. LFM3 found all five required actions but added predictions in every passage. No app changes. The next small test should use fresh clauses with multiple actors and mixed duties, permissions and prohibitions. Ask both models to attach each action to an actor and separate supporting quote.

| Frozen measure | LFM3 1.7B | Groq Qwen3.8 27B |
|---|---:|---:|
| Exact passages | 0/10 | 9/10 |
| Total predictions including unclear | 23 | 9 |
| Reference actions independently located | 8/10 | 8/10 |
| Correct labels among located actions | 7/8 | 8/8 |
| Required actions with no separate match | 0/5 | 1/5 |
| Located duties given the wrong label | 0 | 0 |
| Other located actions called required | 1 | 0 |
| Unmatched required predictions including duplicates | 8 | 1 |
| Unclear predictions | 2 | 0 |
| Invalid responses | 0 | 0 |

## Where the scores need context

At [1026.17](https://www.law.cornell.edu/cfr/text/12/1026.17), Groq identified the disclosure duty but its quote also covered the consumer's ability to retain the disclosure. The single label did not separately identify that option. The frozen scorer rejects the entire combined span. This explains both missing action matches and Groq's unmatched required prediction. There was no invented Groq quote. Treating the nested option as an independent permission is a provisional annotation choice.

LFM3 labeled that nested option required. Its eight unmatched required predictions include two duplicates, five fragments of other actions or conditions and one definition treated as a duty. The definition also prompted two fabricated quotations. Of all 15 unmatched predictions across labels, nine were source fragments without a full anchor, two were duplicates and four failed literal source matching. Those four comprise the two fabrications, one punctuation change and one empty quote. On the two prohibition passages the local model identified the prohibitive wording but split one quote and changed quotation marks in the other. These errors differ from inventing a duty.

## Public passages and audit trail

- [12 CFR 1030.4](https://www.law.cornell.edu/cfr/text/12/1030.4) covers account disclosures.
- [12 CFR 1026.28](https://www.law.cornell.edu/cfr/text/12/1026.28) covers requests for determinations.
- [12 CFR 1030.2](https://www.law.cornell.edu/cfr/text/12/1030.2) covers the account definition.
- [12 CFR 1026.17](https://www.law.cornell.edu/cfr/text/12/1026.17) covers written disclosures.
- [12 CFR 1002.7](https://www.law.cornell.edu/cfr/text/12/1002.7) covers joint credit.
- [12 CFR 1030.6](https://www.law.cornell.edu/cfr/text/12/1030.6) covers fee itemization.
- [12 CFR 1030.3](https://www.law.cornell.edu/cfr/text/12/1030.3) covers multiple consumers.
- [12 CFR 1024.38](https://www.law.cornell.edu/cfr/text/12/1024.38) covers servicing procedures.
- [12 CFR 1030.8](https://www.law.cornell.edu/cfr/text/12/1030.8) covers advertising terminology.
- [12 CFR 1005.31](https://www.law.cornell.edu/cfr/text/12/1005.31) covers remittance disclosures.

[Cases](cases.json) and [scoring protocol](PROTOCOL.md) were frozen before inference. Each provider received identical instructions and just the passage, with a 300-token cap. The reference anchors are used only after inference. No opening text match was found in tracked benchmarks. Training exposure is unknown. Ten hand-selected sentences, only one multi-action case and provisional labels cannot establish generalization to complete documents or RBI requirements. A passing quote match can omit relevant conditions or the actor.

Recount [local](26o-local.jsonl) and [hosted](26o-groq.jsonl) outputs with `python -m benchmark.phase26o.audit`. Run `python -m pytest -q benchmark/phase26o` for regression checks. For fresh inference in the Phase 26L environment use `python -m benchmark.phase26o.run local` and `python -m benchmark.phase26o.run groq` with unused output paths.
