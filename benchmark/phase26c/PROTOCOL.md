# 26C · Does paragraph context help?

Before viewing the new extracted text, freeze a diagnostic of eight fresh Indian banking examples, at least two bank examples and two RBI examples. Select multiple neighboring paragraphs or complete list items on one page, each with one short unambiguous focus excerpt. Include conditions, exceptions and negative controls. No reuse of an earlier PDF hash. Use varied documents as available. This measures selection within supplied context. Manual paragraph boundaries are an experimental input and do not demonstrate automatic reconstruction.

## Paired design

Use the same public text and focus in each arm, in a rotated order. One Groq Qwen3.8 27B model, temperature zero, seed 42, reasoning disabled and a strict schema, up to 384 output tokens per request. No model gets references, file names or prior predictions. No repairs or retries.

1. **Lines** uses the original Phase 26B instruction, numbered physical lines and three outputs.
2. **Paragraphs** uses the same instructions adapted to whole paragraphs and list items. One request for all three outputs.
3. **Separate** uses those same paragraphs, asking independently for evidence of the focused obligation, triggering conditions and exceptions. All three see the whole window. No chaining or automatic reconciliation.
4. **Focus control** returns only the paragraph containing the focus and no qualifications. **Window control** returns all paragraphs and no qualifications.

Score all arms against the same paragraph labels. Map a selected physical line to its containing paragraph, giving the line arm credit for touching any part. Count a non-existent ID as an extra. Also report whether the model returned every original line of the required paragraphs as evidence, without extras. This exposes the effect of expanding even a single line to a paragraph. Report exact sets, extras, misses, positive conditions and exceptions, all-three exact matches and elapsed request time, excluding rate-limit waits. Invalid or failed responses fail the affected fields, including empty roles. No compliance decisions.

## Review and limits

Before any inference, commit the reference sets, cases, source identities, runner and prompt definitions. Obtain a second set of labels from a different model (Groq GPT-OSS 120B) without showing it the original labels or Qwen answers. Complete this pass before Qwen sees the windows. Keep both references unchanged and report sensitivity to disagreements, including full matches on unanimously labeled examples. This is model cross-checking without human adjudication. Each role asks which paragraphs contain that evidence. It does not establish the exact words, legal effect, or whether all obligations were found. Avoid choosing a winner from a small diagnostic.
