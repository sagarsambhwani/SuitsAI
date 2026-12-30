# Reproduce the audit and collect independent reviews

## Recount offline

```powershell
python -m benchmark.phase26d.audit
python -m pytest -q benchmark/phase26d
python -m benchmark.phase26d.audit --pdfs ../VoyagerAI-phase26c/downloads --dataset downloads/contract-nli.zip
```

The first command verifies the archived inputs and recomputes the report. The last also checks the original [Phase 26C PDFs](../phase26c/sources.json) and [ContractNLI archive](https://stanfordnlp.github.io/contract-nli/#download). Use the Phase 26C environment. The SHA-256 of the uncompressed test JSON must be `460267b56052a2dc5aead98eb35eadef9e6734d5723d37b4a9790e410f812387`. These commands require no API access. The external adapter sends public agreement text to Groq only with an explicit `--send` argument and a new output path. Previously scored items cannot become fresh tests.

## Bank review

```powershell
python -m benchmark.phase26d.review ../VoyagerAI-phase26c/downloads --export downloads/bank-review.html
```

Give two reviewers separate blank copies of the generated form. Work independently, without consulting model predictions or the earlier labels. The form operates locally. Original PDF links are optional external links. Nothing is submitted when exporting. Answers stay in memory until the page closes, so export each completed review. Keep reviewer files private.

Each selection is a whole interpretation of a focused rule. Mark every required evidence paragraph including context. Mark conditions and exceptions as subsets of that selection. Add complete alternatives only where each would be acceptable on its own. Explain ambiguous boundaries or mark the case unresolved. A single extra paragraph can change the apparent scope of a rule.

```powershell
python -m benchmark.phase26d.review ../VoyagerAI-phase26c/downloads --reviews downloads/first.json downloads/second.json
```

If cases are pending, prepare a third blind packet for them and score again after a separate reviewer resolves them.

```powershell
python -m benchmark.phase26d.review ../VoyagerAI-phase26c/downloads --reviews downloads/first.json downloads/second.json --export-pending downloads/pending.html
python -m benchmark.phase26d.review ../VoyagerAI-phase26c/downloads --reviews downloads/first.json downloads/second.json --adjudication downloads/third.json
```

The importer validates packet fingerprints, distinct reviewer IDs, source positions, complete alternatives and rationales. A third reviewer can resolve a dispute or leave it pending. Matching sets are compared without combining alternatives. The reviewed report shows the reviewed denominator alongside the full case count. Original strict scores are unchanged. Reviewer IDs are self-declared. Independence and expertise must be confirmed outside the tool. This process can adjudicate the old diagnostic but cannot make already seen material blind again.
