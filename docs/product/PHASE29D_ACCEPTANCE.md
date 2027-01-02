# Phase 29D · End-to-end acceptance testing

**Branch:** `recovery/29d-acceptance` (from `recovery/29c-live-ui` at `2941d683a0db7de900d59453d6cc8d2b577382cd`).  
**Scope:** Live browser acceptance testing, offline-laptop scenario, mobile usability, one-click Windows worker launcher, lightweight worker online/offline indicator, and small UI/CSP polish. Zero billing, no new infrastructure, no R2/Queue, no changes to `benchmark/phase28/` or evaluation fixtures.

## Live E2E acceptance results

Tested directly against `https://suitsai-workspace.vercel.app` (Playwright Chromium) → `https://suitsai-jobs-api.djsagarsambhwani.workers.dev` → D1 `suitsai-jobs-db` → outbound laptop poller (`F:/NewWorkspace/VoyagerAI-phase24/.venv/Scripts/python.exe -m apps.worker.poller --once`) → real Phase 28 LFM3 Vulkan inference.

Synthetic pair (generated in scratch, no fixtures modified):
- Regulation: *"The issuer must resolve a billing complaint within 10 business days after receiving written notice."* (`1,445` bytes)
- Policy: *"The issuer must resolve a billing complaint within 30 business days after receiving written notice."* (`1,443` bytes)

| Time | Check | Result |
| --- | --- | --- |
| `0.8s` | Open live SuitsAI URL | `200`, title `SuitsAI · Compliance workspace` |
| `5.2s` | Connect via `Live jobs` password input (token read locally, never logged) | Connected, saw `1` existing completed job (from 29B) |
| `9.1s` | Upload PDFs + check public-only box + **Queue analysis** (poller **offline**) | Banner: `Queued · waiting for laptop worker · Checking every 5s` |
| `16.2s` | Offline hold check (`7s`, past one poll cycle) | Still `queued` |
| `17.8s` | Page refresh while offline | Queued job persisted in `Live jobs`; **Watch** restored banner |
| `17.8s` | Start real outbound laptop poller (Phase 28 LFM3) | Claimed job automatically |
| `23.8s` | Live stage transition | `Downloading & checking PDFs · Attempt 1/3` |
| `29.9s` | Live stage transition | `Running Phase 28 analysis · Attempt 1/3` |
| `78.1s` | Completion & auto-open (`60.3s` poller → UI, `72.9s` total E2E) | `1` finding (`Potential gap`), exact quotes (`10 business days` vs `30 business days`), suggested amendment with Copy button |
| `95.5s` | Page refresh after completion | `2` completed jobs listed in `Live jobs`; reopened cleanly |
| `95.7s` | Mobile `390×844` usability check | Report `scrollWidth <= innerWidth`: `true`; modal: `true` |
| — | Page errors / HTTP `>=400` responses | `[]` / `[]` |

## Small improvements applied in 29D

1. **One-click Windows worker launcher:** [apps/worker/start-worker.cmd](../../apps/worker/start-worker.cmd) uses the existing Phase 24 venv, loads `.env.worker` (explicitly gitignored), prints clear setup steps if missing, and keeps the window open on exit.
2. **Lightweight laptop worker availability indicator:** Added one nullable column (`worker_last_seen_at`) to `storage_budget` via [0002_worker_presence.sql](../../apps/api/migrations/0002_worker_presence.sql). Updated whenever the poller calls `/v1/worker/claim`; `GET /v1/jobs` returns `worker: { online, last_seen_at }` (`online` when seen within `35s`). Displayed in the sidebar and `Live jobs` modal. Falls back safely to `Offline` if not yet migrated.
3. **UI/CSP polish found during screenshot inspection:**
   - Wrapped the connected status bar in `.cloudMetaBar` so the mobile modal no longer breaks the API URL across 4 narrow lines.
   - Removed duplicate `"completed Completed"` label on completed job rows.
   - Added explicit `script-src 'self'` to `apps/web/vercel.json` CSP to eliminate the browser fallback console notice.

## Secure setup for everyday use

### 1. Where to keep and obtain tokens
- Raw bearer tokens are **never** stored in Git, source code, chat, browser URLs, or Cloudflare API plaintext. Cloudflare stores **only SHA-256 hashes** in the Worker secret `AUTH_TOKENS_SHA256_JSON`.
- For local smoke use, the generated tokens live only in your local scratch folder (`29b-secrets/client.tok` and `29b-secrets/worker.tok`). Before ongoing use, **rotate** them by generating two new random tokens locally, saving only their SHA-256 hashes into Cloudflare Worker secret `AUTH_TOKENS_SHA256_JSON`, and deleting the scratch files:
  - Client token: `{"owner":"<you>","role":"client"}`
  - Worker token: `{"owner":"<laptop>","role":"worker","scope":"global"}`

### 2. Using the web app (client token)
1. Open https://suitsai-workspace.vercel.app.
2. Click **Connect cloud** (or **Live jobs** in the sidebar).
3. Paste your **client token** (stored in `sessionStorage` for that browser tab only; cleared on tab close or **Disconnect**).
4. Upload two approved public/synthetic PDFs (`<= 8 MB` each, `<= 16 MB` combined), tick the confirmation box, and click **Queue analysis**.

### 3. Starting the laptop worker (one click)
1. Create `F:\NewWorkspace\VoyagerAI-29d\.env.worker` (gitignored):
   ```ini
   SUITSAI_API_URL=https://suitsai-jobs-api.djsagarsambhwani.workers.dev
   SUITSAI_WORKER_TOKEN=<your-worker-bearer-token>
   ```
2. Double-click `apps\worker\start-worker.cmd`. Keep the window open while processing jobs; the SuitsAI UI will show **Laptop worker: Online** within ~10 seconds.

## Final closeout checks (before merging 29B–29D into `recovery/product-v1`)

- **Heartbeat presence:** `apps/api/src/worker.mjs` now updates `storage_budget.worker_last_seen_at` on both `/v1/worker/claim` and `/v1/worker/jobs/:id/heartbeat`, so the worker stays `Online` during >35s inference runs. (`apps/api`: **10/10** passing.)
- **Windows launcher verified:** Ran `apps/worker/start-worker.cmd` with a real gitignored `.env.worker` file; it launched cleanly and brought the live UI indicator to **`Laptop worker: Online`**.
- **Final live browser test on latest deployment (`dpl_6P6vhFPRpXqWbpyh3p1j1tws139W`):** Verified `workerOnline: true`, `noDuplicateText: true`, `mobileNoOverflow: true` (`390×844`), `consoleWarningsErrors: []` (CSP fallback notice gone), and `pageErrors: []`.
- **Deployed Worker parity:** Live `suitsai-jobs-api` carries the exact same runtime logic as `apps/api/src/worker.mjs` (heartbeat update + claim update + `ALLOWED_ORIGIN` + `Access-Control-Expose-Headers`). Note: minor comment-only byte difference (`55,097` LF bytes in Git vs `54,890` LF bytes deployed via API patch).
- **Permanent local credential setup:** Keep raw tokens out of Git/chat/cloud. Store `SUITSAI_API_URL` and `SUITSAI_WORKER_TOKEN` in a gitignored `.env.worker` in the product worktree (`F:/NewWorkspace/VoyagerAI-product/.env.worker`), keep client tokens in browser `sessionStorage` only (paste into **Live jobs**), and store **only SHA-256 hashes** in Cloudflare Worker secret `AUTH_TOKENS_SHA256_JSON`. Rotate the temporary scratch tokens after review and delete the scratch folder.

## Unresolved issues / honest limitations

- General compliance accuracy on real full-length bank circulars remains unproven — starting in **Phase 30** (`recovery/30-real-world-baseline`).
- `voyagerai-workspace.vercel.app` alias is still attached alongside `suitsai-workspace.vercel.app`.
- Temporary scratch tokens in conversation scratch storage should be rotated before long-term daily use.

