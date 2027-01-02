# SuitsAI Jobs API (Phase 29B)

Zero-dependency Cloudflare Worker (ES module) providing the versioned, authenticated job bridge backed solely by Cloudflare D1 (`JOBS_DB` → `suitsai-jobs-db`).

- **No billing / no card:** no R2, no Queue.
- **Migration:** `migrations/0001_jobs.sql`
- **Entrypoint:** `src/worker.mjs` (`fetch` + `scheduled` cleanup)
- **Binding:** `JOBS_DB` → `suitsai-jobs-db`
- **Secret (never commit):** `AUTH_TOKENS_SHA256_JSON` — JSON map of `<sha256-hex-of-bearer-token>` to `{"owner":"<owner>","role":"client"|"worker"}`
- **Optional var:** `ALLOWED_ORIGIN` (CORS disabled when unset)

Run tests locally (Node 22/24 with built-in `node:sqlite`):

```bash
npm test
```

See [docs/product/PHASE29B_JOB_BRIDGE.md](../../docs/product/PHASE29B_JOB_BRIDGE.md) for the full contract and deployment checklist.
