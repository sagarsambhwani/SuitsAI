# VoyagerAI · Product board

**Source of truth for SuitsAI**  ·  Human approval required

> Help a compliance officer explain what a rule requires, where the bank falls short and which change the evidence supports.

| Build first | Design toward | Access through |
| --- | --- | --- |
| Policy comparison and cited gaps | Enterprise controls, evidence and continuous monitoring | A regulatory copilot over the same findings |

### Five questions every review must answer

1. **Requirement** — What does the regulator require, and when?
2. **Applicability** — Which jurisdiction, entity, product and event does it cover?
3. **Current practice** — What does policy promise? What do operational records prove?
4. **Gap** — Which obligation is unmet, contradicted or still unproven?
5. **Change** — What should change, who owns it and why?

### Delivery board

| Focus | Work |
| --- | --- |
| Now | Isolate obligations and compare evidence for the same event. Preserve ambiguity. |
| Next | Resolve exceptions, amendments and entity scope across pages and versions. |
| Then | Trace affected controls, prioritize risk and propose changes for human review. |
| Release | Require independent evaluation, passing integrations and human sign-off. Keep failed cases visible. |

### The unit of reasoning

Extract both sides independently. Retain actor, trigger, condition, required action, deadline, time basis, compensation, exceptions and source version. Link each claim to a document, page, exact quotation and location.

**Example** · When an ATM debits an account without dispensing cash, compare that event's reversal deadline and daily compensation together. A card transfer or merchant purchase in the next row belongs to a separate review.

### How evidence becomes a decision

**Read** → preserve tables, headings, footnotes, references and versions.  
**Interpret** → identify obligations, scope, exceptions and equivalent terms.  
**Compare** → match like events, then test amounts, units, dates and dependencies.  
**Verify** → challenge conclusions independently and ask for missing evidence.  
**Act** → assess impact, propose remediation, obtain approval and preserve history.

A changed circular can affect an obligation, business unit, policy clause, operational control, system and evidence record. Track these links before introducing graph infrastructure.

### Verdicts and proof

| Verdict | Required basis |
| --- | --- |
| Compliant | Evidence covers every applicable requirement in the stated scope. |
| Partially compliant | Evidence establishes both satisfied and unmet parts. |
| Non-compliant | A specific applicable requirement is demonstrably violated. |
| Conflicting evidence | Relevant sources disagree and precedence is unresolved. |
| Insufficient evidence | The available material cannot support a conclusion. |
| Not applicable | Evidence establishes exclusion from scope. |

**Policy alignment and operational compliance are separate findings.** A written promise cannot prove execution. These verdicts describe the target product. A matching number alone is only a preliminary observation.

### Guardrails

- Retrieval proposes candidates. Model agreement and similarity scores cannot prove compliance.
- Use language models for interpretation and explicit rules for checkable constraints. Never invent evidence, missing dates or successful results.
- Compare individual obligations. Preserve scope and ask for more evidence when necessary.
- Keep benchmarks independent. Preserve original failures and report abstentions separately.
- Add agents or infrastructure only for a demonstrated need. Never publish automatically.
- Humans own decisions. The eventual extent of autonomous analysis remains open.

[Current local preview](RECOVERY.md) · [Release evidence](benchmark/FIRST_RUN.md)

### Hybrid reasoning and independent verification

**Target architecture** · The application currently controls the order of checks. The next design also lets the model request checks while reasoning.

1. **The model can ask for help.** It may call `check_scope`, `compare_values` or `verify_citation` to investigate a question before proposing a finding. Each tool returns the evidence it used, the result and any missing inputs.
2. **The application must verify the proposal.** It independently runs every applicable check against the original evidence, even when the model skipped a tool or supplied incorrect arguments. The model cannot waive a check or override its result.
3. **A human decides.** Missing evidence, unresolved exceptions or disagreement between the model and the checks must be visible to the reviewer and block automatic clearance. Every proposed change requires human approval.

**Example** · For a minimum of ₹100 per day, the comparison tool can flag a ₹50 daily shortfall in a proposed ₹50 rate. The application must still confirm that the same event, conditions, currency and time basis apply. The calculation alone cannot establish compliance.

### Paired model evaluation

Every model-facing benchmark should include a local baseline and a larger Groq model. Freeze the same source inputs, labels, prompts per variant, output budget and scoring before inference. Track provider settings and run each variant on both models. Report omissions, incomplete runs, invalid outputs and deferrals separately. Count unique cases and keep fresh evaluation documents separate from development examples.

Use only approved public or synthetic material for hosted tests. Keep confidential sources local and flag the missing comparison. Neither model supplies the reference answers. Deterministic unit tests run independently of inference. [First paired role extraction trial](benchmark/phase26l/REPORT.md)

### Automation priority

Full automation of compliance analysis is the primary goal. This resolves the earlier open question about the scope of autonomous analysis. The system should ingest source documents, interpret applicable obligations and amendments, compare policies, identify gaps, draft changes and verify findings against evidence. Measure correct autonomous decisions, missed duties, unsupported findings and unresolved cases on unseen material. Analyst time savings are secondary. Existing human approval and publication controls remain in place while reliability is established.
### Later benchmark coverage

Keep Phase 26W on local and Groq models. After 26W, include Google Gemini as a third comparison on a small, preselected sample of public or synthetic cases within the available free quota. Check model identifiers and limits at that time, including whether the name "Hydrogen" identifies an available model. Use identical cases and scoring across all three providers and report the matched subset separately. Keep the main benchmark independent of Gemini availability.

### Product deployment plan

Use Vercel, Cloudflare and the owner's laptop for the first deployed version. Target free-tier usage. Oracle Cloud is outside the current plan.

- Vercel hosts the frontend and development previews for eligible non-commercial use.
- Cloudflare handles authentication, the API, D1 job records, R2 document storage and the queue. Keep job state in D1 so queued work survives a laptop outage.
- The laptop runs the existing Python analysis pipeline. It connects outbound to claim jobs. Live analysis requires the laptop to be awake, online and running the worker. When offline, show pending jobs accurately and keep saved cloud results available.
- Keep confidential local-only material off cloud storage and hosted model APIs. Public demos use sanitized data.

Build the visible frontend first, then cloud persistence and the worker connection. This is a plan, not a deployment status.

### Phase 29B hosting revision (D1-only, zero billing)

This decision supersedes the earlier R2 and Queues assumptions in the product deployment plan while keeping the same reliability and privacy goals.

- Use **Cloudflare D1 only** (`suitsai-jobs-db`, bound as `JOBS_DB`) for job state, temporary chunked PDFs, and chunked `review.json` reports. Do **not** enable R2 (requires a billing profile/card on file) or a separate Queue for v1.
- Enforce zero-billing free-tier limits: `8 MB` per PDF, `16 MB` combined per job, `200` pages, `500,000` extracted characters, `512 KiB` chunk rows, `2 MB` chunked report cap, `250 MB` active PDF budget (atomic reservation, max `15` full-sized concurrent jobs), separate `150 MB` report budget, and `72-hour` temporary PDF retention with cleanup on completion, expiry, and `scheduled()` cron.
- Keep `benchmark/phase28/` unchanged behind an outbound-only laptop Python poller (`apps/worker/poller.py`). No inbound laptop endpoint. Approved public or synthetic pairs only; confidential PDFs stay strictly local.
- Enforce fail-closed bearer-token authentication (`AUTH_TOKENS_SHA256_JSON` Worker secret with distinct `client`/`worker` roles and owner isolation), lease renewal, and fencing by `lease_token_hash` and `attempts`. Never expose credentials in Git, logs, prompts, or client code.

### Six-layer deterministic-first architecture decision (Phase 31 direction)

The Phase 31 prototype (`recovery/31-proto-structured` @ `c7b71a6`) demonstrated clear gains over the Phase 28 `pypdf` char-window pipeline on the RBI 2026 vs. Bank of Baroda 2023 pair. We are adopting the **six-layer deterministic-first architecture** as SuitsAI's intended product direction:

1. **Layer 1 — Document reconstruction (deterministic + selective OCR, no LLM):** Layout-aware digital extraction + table extraction + selective OCR only for scanned/difficult regions. Canonical representation is structured JSON; Markdown is a derived human-readable view.
2. **Layer 2 — Document ontology & structural graph (deterministic, no Neo4j yet):** Headings, numbered clauses/sub-clauses, footnotes, tables, `CONTAINS`, `CONTINUES_ON`, `REFERENCES`, and disjoint immutable span IDs (`R-*` vs. `P-*`). Plain JSON and relational tables (no graph database until justified).
3. **Layer 3 — Regulatory impact discovery:** ToC/section matching, BM25/keyword/embedding retrieval, metadata/applicability, and explicit cross-reference expansion to map regulations across multiple affected bank policies.
4. **Layer 4 — Evidence-grounded compliance reasoning:** Reasoning LLM operates on reconstructed clauses, exceptions, and tables using disjoint span IDs (`R-*` / `P-*`) rather than verbatim quote reproduction.
5. **Layer 5 — Deterministic verification & independent evaluation:** Deterministic checks (IDs, scope, currency, amounts, day units, bounds) plus an independent evaluator (`supported` / `uncertain` / `rejected`, no uncalibrated LLM confidence percentages). Genuinely unresolved items remain visible for human review.
6. **Layer 6 — Human approval, drafting, redlining & end-to-end revalidation:** Proposed amendments require human approval, followed by deterministic + evaluator rechecking of the patched policy before final sign-off.

**Production vs. prototype status (explicit distinction):**
- **Production / deployed today:** Vercel SuitsAI UI (`apps/web`), Cloudflare D1-only Worker (`apps/api`), outbound Python poller (`apps/worker`) wrapping unchanged **Phase 28** (`pypdf` char windows).
- **Prototype / experimental only (NOT production):** `benchmark/phase31p/` (tested on 1 digital document pair with `gemini-3.1-flash-lite` for both reasoner and evaluator, no OCR implementation yet, no second-pass loop yet, no multi-policy catalogue, no automated redline revalidation). Generalization and reconstruction quality must be audited (Phase 31A+) before moving components into production services.

### Phase 31D reconstruction service decision (`services/reconstruction`)

Following Phase 31B (`0684244`) and blind Phase 31C validation (`d75e72c`, conditional GO on 10 unseen PDFs / 227 pages), deterministic LLM-free document reconstruction is promoted into **`services/reconstruction/`** as the reusable application service foundation:

- **Interface & outputs:** `reconstruct_document(pdf_path, ...)` (plus `reconstruct_document_async` thread wrapper for background OCR) returns canonical structured JSON (`canonical.json`, schema 3), derived hierarchical Markdown (`document.md`), structural graph (`graph.json`), flat provenance-bound `evidence_spans`, quality report (`quality.json`), `warnings`, and `unresolved_regions`. Zero generative LLM calls.
- **Three Phase 31C blockers fixed generically:** (1) line-level (not block-level) table-overlap exclusion preserving adjacent prose with tight bboxes; (2) separate internal `section` vs. `clause` targets plus external statutory reference classification (`reason='external_reference'`); (3) explicit `scanned_tables_not_extracted` warning, digit-normalized repeating OCR header/footer deduplication, and background-ready async OCR execution reusing `services/extraction/models.py` (`RapidOCR`).
- **Local caching:** Content-addressed under `data/reconstruction_cache/` by `SHA-256(pdf) + RECONSTRUCTION_VERSION + SHA-256(config)`. No new database or infrastructure service.
- **CLI & visual inspector:** `python -m services.reconstruction <pdf> [--viewer]` generates artifacts and the side-by-side local HTML inspector.
- **Holdout inventory reconciled:** `benchmark/phase31d/HOLDOUT_LEDGER.md` reconciles why 31B cited `40` (`PAIRS.md` §3 omitted `11` manifest PDFs) vs. 31C's `41` remaining (`60` manifest - `9` seen in 30–31B - `10` consumed in 31C = `41` untouched; `0` consumed in 31D).
- **Production status unchanged:** Deployed SuitsAI UI, D1 Worker, and outbound poller continue wrapping unchanged **Phase 28**. Integration of `services/reconstruction/` into the live pipeline remains gated on Codex review and subsequent phases.

