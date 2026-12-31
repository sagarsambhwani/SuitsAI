# Phase 26L | Copy text or select word ranges?

Groq Qwen3.8 27B copied all required fields correctly on 9/12 clauses and selected ranges correctly on 1/12. LFM3 1.7B achieved zero fully correct clauses in both formats. Keep copying as the benchmark baseline.

[Protocol](PROTOCOL.md) | [Frozen inputs and references](cases.json) | [Paired scores](results.json) | [Local replies](26l-local.jsonl) | [Groq replies](26l-groq.jsonl)

## Same tasks on both models

Each model received twelve synthetic clauses in both formats. Each pair uses the same instruction, user message, JSON field schema, temperature zero, seed 26 and output cap of 300. One arm asks for copied phrases. The other numbers every whitespace-delimited word and requests inclusive ranges like "3-5". Both require six strings. Neither schema forces numeric syntax. Provider-specific chat templates, decoding constraints, model family and quantization can affect results. This comparison cannot isolate parameter count.

| Model and format | Exact | Present fields | Spurious | Invalid cases |
|---|---:|---:|---:|---:|
| Local copy | 0/12 | 27/47 | 21/25 | 0 |
| Local ranges | 0/12 | 0/47 | 25/25 | 12 |
| Groq copy | 9/12 | 44/47 | 2/25 | 0 |
| Groq ranges | 1/12 | 35/47 | 4/25 | 3 |

Exact requires all six fields including the empty ones. Field recall counts only present reference spans. Spurious counts nonempty responses on absent fields, including malformed values. Invalid counts clauses with any malformed field or incomplete output. An invalid field fails even if the correct response is empty. Both arms normalize case, whitespace and trailing punctuation. Valid fields still contribute diagnostic recall when a different field fails.

Groq copying won nine pairs, lost one and tied twice. Both local methods failed all twelve. Local copying found all ten required actions, but filled 21 of 25 fields that should remain empty. Local selection repeatedly returned words where ranges were required.

On case 8 Groq copying included "after approval" in the deadline and left the trigger empty. On case 9 it extracted an action and deadline from a permission. On case 10 it extracted "excludes hazardous goods" instead of the longer reference "This requirement excludes hazardous goods". That last miss illustrates how exact boundaries can penalize a meaningful answer.

## Limits and decision

These author-labelled clauses were frozen before inference. No independent reviewer has checked them. The two no-duty examples test empty outputs. The sample is small and intentionally simple. It measures extraction from one short passage. PDF coverage, retrieval, comparisons across documents and real policy judgments remain untested here. The task changed from 26K, which asked for a comparison and fields for two passages in a single answer.

For the next evaluation, preserve copying as a baseline. Compare it with choosing among a short list of complete phrases by ID. Score the candidate generator separately so a missing phrase cannot be blamed on the selector. Include distractors, paraphrases and exceptions in fresh independently reviewed public examples.

## Reproduction

Run from the checkout root using the project Python environment. The first two commands use only the committed outputs. The replay checks all 48 message fingerprints and rejects missing rows, input drift or changed model identifiers.

```sh
python -m benchmark.phase26l.audit
python -m pytest -q benchmark/phase26l
```

For new inference use a fresh working directory under the checkout for downloads, with no pre-existing run files. Run python -m benchmark.phase26l.local from the checkout root with the existing Windows llama.cpp lab and LFM3 weights configured as in Phase 26K. Run python -m benchmark.phase26l.hosted to submit only the frozen synthetic examples to Groq. The runner reads the credential from the environment or a hidden prompt. Keep new files separate from the reference run. One [rate limit](rate-limits.jsonl) interrupted request 11. The first ten answers were preserved. The remaining fourteen ran at seven-second spacing. No completed answer was retried.
