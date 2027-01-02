# Phase 29B · D1-only Job Bridge

**Branch:** `recovery/29b-job-bridge` (from `recovery/product-v1` at `c305b5fc2cbaa4f21d51f00989845a3d47c55f9f`).  
**Scope:** Backend job bridge only. No frontend (`apps/web`), Vercel, or unrelated Cloudflare resource changes. Phase 28 engine (`benchmark/phase28/`) is unchanged.

## Architecture

```text
Client / UI (29C) ──HTTPS──► Cloudflare Worker (apps/api/src/worker.mjs)
                                     │
                                     ▼ (binding: JOBS_DB)
                             D1: suitsai-jobs-db
                     (jobs + storage_budget + chunked PDFs + chunked reports)
                                     ▲
Laptop outbound poller ──HTTPS──────┘
(apps/worker/poller.py → benchmark.phase28.__main__.run)
```

No R2, no Queue, no billing profile/card, no inbound laptop port. Approved public or synthetic pairs only (`approved_public_only: true` enforced by both API and DB `CHECK` constraint).

## Caps and budgets (D1 free tier)

| Parameter | Limit | Enforcement |
| --- | --- | --- |
| Individual PDF | `8,000,000` bytes | API + DB `CHECK` + poller |
| Combined job | `16,000,000` bytes | API |
| Pages per PDF | `200` | Python runner + completion validator |
| Extracted chars per PDF | `500,000` | Python runner (`services/review/documents.py`) |
| Storage chunk | `524,288` bytes (512 KiB) | API + DB `CHECK` (safe under D1's 2 MB row cap) |
| Saved report | `2,000,000` bytes, chunked | API + poller (`report_chunks`) |
| Active PDF budget | `250,000,000` bytes | Atomic `storage_budget` reservation |
| Max simultaneous full-sized jobs | `15` | Atomic `storage_budget` reservation |
| Separate report budget | `150,000,000` bytes | Atomic `storage_budget` charge on completion |
| Temporary PDF retention | `72 hours` | Immediate delete on completion/terminal fail + `scheduled()` cron + lazy cleanup |
| Abandoned upload window | `1 hour` | `upload_expires_at` expiry + cleanup |
| Worker lease duration | `5 minutes` | Renewed by heartbeat thread; fenced by `lease_token_hash` + `attempts` |
| Max processing attempts | `3` | Retry on transient errors/expired leases within 72h TTL |

Remaining ~100 MB inside D1's 500 MB free per-DB cap absorbs SQLite overhead, metadata, and indexes.

## Authentication and authorization (fail-closed)

- Single Worker secret: `AUTH_TOKENS_SHA256_JSON` mapping lowercase SHA-256 hex of each bearer token to:
  - Client: `{"owner": "<owner-id>", "role": "client"}`
  - Scoped worker: `{"owner": "<worker-id>", "role": "worker", "owners": ["<owner-id>"]}`
  - Global single-operator laptop worker: `{"owner": "<worker-id>", "role": "worker", "scope": "global"}`
- A `worker` entry **must** explicitly declare either `scope: "global"` or a non-empty `owners` allowlist; otherwise authentication rejects it (fail-closed). In the single-operator deployment, the owner's laptop worker uses `scope: "global"` across approved public/synthetic pairs only; multi-tenant deployments should use `owners` allowlists.
- Raw tokens are never stored in D1, Git, prompts, or logs.
- Missing or malformed secret returns `503 auth_not_configured` (never fails open).
- Constant-time comparison iterates every configured token hash.
- **Role isolation:** `client` tokens can only access `/v1/jobs*` scoped to their own `owner` (cross-owner lookups return `404`). `worker` tokens can only access `/v1/worker/*` within their declared `scope`/`owners`.
- **Lease fencing:** Only the SHA-256 hash of each opaque 256-bit `lease_token` is stored in D1. Every worker mutation (heartbeat, PDF download, report chunk insert, complete, fail) atomically checks active state, `lease_token_hash`, `attempts`, `lease_expires_at > now`, and `expires_at > now`, and verifies affected row counts. All chunk deletions run **after** conditional state transitions succeed and never match `completed` jobs. Stale workers receive `409 stale_lease`.
- **Streaming body bounds:** Request bodies (JSON and binary chunks) are bounded while streaming via `ReadableStream.getReader()`, even when `Content-Length` is missing or spoofed.
- **No credential forwarding on redirects:** The Python poller disables HTTP redirects completely so bearer and lease tokens are never forwarded to another host.
- **Report chunk isolation:** `report_chunks` primary key is `(job_id, attempt, chunk_index)`, preventing chunks from abandoned attempts from mixing with retries.
- **Safe async error boundary:** All async route handlers are awaited inside `handleRequest`'s `try/catch`, returning `500 internal_error` with no stack trace, SQL, or token details.
- **Report schema parity:** `validateReviewReport` enforces the full `apps/web/src/data.ts` `review` contract (extraction counts, sites/variants/quotes, comparisons, finding links/quotes, draft invariants, and exact `rule.source`/`policy.source` SHA-256 match) before marking `completed`.
- **CORS:** Disabled by default; enabled strictly for exact `ALLOWED_ORIGIN` match when configured.
- **Public health probe:** `GET /v1/health` returns `{ "ok": true, "version": 1, "mode": "d1-only" }` with no sensitive data.

## API v1 contract

### Client endpoints (`role: "client"`)

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/v1/jobs` | Create job and atomically reserve PDF capacity (`Idempotency-Key` supported per owner). Requires `approved_public_only: true`, distinct `rule.sha256` / `policy.sha256`. |
| `PUT` | `/v1/jobs/:id/files/:side/:chunkIndex` | Upload binary chunk (`side`: `rule`\|`policy`, `<= 512 KiB`). Verifies exact chunk length, `%PDF-` magic on chunk 0, and optional `X-Chunk-Sha256`. Idempotent on identical bytes; `409` on conflict. |
| `POST` | `/v1/jobs/:id/finalize` | Verifies all chunks, byte counts, `%PDF-`, and full SHA-256 (uses Workers `DigestStream` when available). Transitions `uploading` → `queued`. Idempotent if already `queued`. |
| `GET` | `/v1/jobs` | List owner's jobs (newest first, `?limit=1..50`). |
| `GET` | `/v1/jobs/:id` | Read owner's job metadata and status. |
| `GET` | `/v1/jobs/:id/report` | Download validated `review.json` (`X-Report-Sha256` header) for `completed` job. |
| `DELETE` | `/v1/jobs/:id` | Delete owner's job, PDF chunks, and report chunks; atomically release budgets. |

### Worker endpoints (`role: "worker"`)

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/v1/worker/claim` | Runs lazy cleanup, atomically claims oldest `queued` job (`attempts += 1`), returns `job` + one-time `lease_token`. |
| `POST` | `/v1/worker/jobs/:id/heartbeat` | Extends lease by 5m (capped at `expires_at`), sets `state='running'`, updates safe `stage`. |
| `GET` | `/v1/worker/jobs/:id/files/:side/:chunkIndex` | Downloads PDF chunk with `X-Lease-Token` and `X-Job-Attempt` headers. |
| `PUT` | `/v1/worker/jobs/:id/report/:chunkIndex` | Uploads report chunk (`<= 512 KiB`) scoped to `(job_id, attempt)`. Idempotent on identical bytes. |
| `POST` | `/v1/worker/jobs/:id/complete` | Validates chunked report bytes, SHA-256, UTF-8 JSON, `review_required === true`, exact `rule.source` & `policy.source` SHA-256 match, page bounds, and draft invariants. Atomically charges report budget, marks `completed`, deletes `pdf_chunks`, releases PDF reservation, and drops prior-attempt `report_chunks`. |
| `POST` | `/v1/worker/jobs/:id/fail` | Records allowlisted `error_code` + sanitized message. Re-queues on `retryable: true` while `attempts < max_attempts` and within 72h TTL; otherwise marks `failed` and cleans up chunks + reservation. |

## State machine

```text
uploading ──(finalize)──► queued ──(claim)──► leased ──(heartbeat)──► running
    │                        │                   │                       │
    │ (1h upload TTL)        │ (72h TTL)         ├──(complete)──► completed (PDFs deleted)
    ▼                        ▼                   ├──(retryable / lease expiry)──► queued
 expired                  expired                └──(terminal / max_attempts)──► failed (PDFs deleted)
```

`DELETE /v1/jobs/:id` removes any owner-scoped job and releases whichever budget (`active_pdf_*` or `used_report_bytes`) it holds.

## Laptop poller (`apps/worker/poller.py`)

Stdlib-only Python poller. Required environment variables (never commit values):

- `SUITSAI_API_URL`: `https://...` Worker base URL (`http://127.0.0.1` / `localhost` allowed only for local tests).
- `SUITSAI_WORKER_TOKEN`: bearer token matching a `role: "worker"` SHA-256 entry in `AUTH_TOKENS_SHA256_JSON`.
- Optional: `SUITSAI_WORKER_ID` (default `laptop-worker`), `SUITSAI_RUNS_DIR` (default `data/runs`), `SUITSAI_POLL_INTERVAL` (default `10`), `SUITSAI_HEARTBEAT_INTERVAL` (default `60`).

```bash
python -m apps.worker.poller --once   # process at most one job
python -m apps.worker.poller          # continuous outbound poll loop
```

Verified source PDFs are staged atomically and retained under ignored local `data/runs/<job_id>-a<attempt>/sources/{rule,policy}.pdf`, with Phase 28 outputs retained at `data/runs/<job_id>-a<attempt>/output/review.json` (and `review.html`). Unverified or corrupted downloads are discarded during staging.

## Verification commands

```bash
# Worker API tests (Node 22/24, built-in node:sqlite)
cd apps/api && npm test

# Python poller tests (use project virtualenv)
python -m pytest -q tests/test_worker_poller.py
```

## Known limitations / risks to verify at deploy time

1. **Free-tier CPU time on 8 MB finalize:** `DigestStream` avoids buffering all 8 MB in RAM, and we still must verify an actual 8 MB synthetic PDF against Cloudflare Workers Free CPU limits post-deploy.
2. **D1 free-tier cron trigger quota:** Post-deploy, confirm a cron schedule (e.g., hourly `0 * * * *`) can be attached without hitting account cron limits. Lazy cleanup already runs on create/list/get/claim as a fallback even if cron isn't active.
3. **Auth secret rotation:** Provisioned via Cloudflare Worker secrets outside Git. No user signup/OAuth UI yet (scoped to Phase 29C).
4. **No browser UI change yet:** `apps/web` still shows saved examples until Phase 29C.
