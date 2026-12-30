# Phase 26B · Paired hosted model check

Replay the [original diagnostic](../phase26b/PROTOCOL.md) on Groq using Qwen3.8 27B with strict JSON schema and reasoning disabled. This is an additional arm on previously exposed examples. Keep every original reference label, case order, excerpt, prompt and output field. Check each message against all three local arms before making any request. Public source windows only. Do not send labels, file names, case identifiers or full PDFs.

Reuse the same two groups of five with a synthetic warm-up before each. Wait seven seconds between calls for the hosted rate limit. No retries on scored cases, tuning or replacement. Stop on a failed initial practice call or authentication failure. Reuse temperature zero, seed 42, output cap 384 and the original set scorer. A malformed, failed or truncated reply earns zero. Record all attempts. The provider controls context allocation and hardware. Record end-to-end request latency separately from pacing, excluding the warm-ups. Do not infer device memory from a hosted endpoint.

Freeze the adapter before sending cases. Compare required, extra and nonexistent line IDs, exact evidence, condition and exception sets, and fully correct cases. Retain the single-curator and preselected-window limitations. No application changes or automated compliance judgments.
