# VoyagerAI development workspace

Phase 29A delivers the report viewer and the bridge to the existing local two-PDF runner. It has no hosted processing, authentication, queue or cloud storage. The offline sample replays recorded outputs over three seconds. Stage durations are illustrative. No sample represents a current compliance assessment. Source pages in samples are test fixtures, including two short public-source inputs.

## Repository layout

| Folder | Purpose |
| --- | --- |
| apps/web | React, Vite and TypeScript app. This is the entire frontend deployment root. |
| apps/worker | Local command that uses Phase 28 and a separate offline sample exporter. No network listener. |
| data | Local PDFs and run folders excluded from Git. |
| benchmark/phase28 | Current pipeline, frozen inputs, initial scores and review safeguards. |
| services | Existing Python libraries and review application. |
| frontend and demo | Historical UI and static demo kept intact. |

## Open the frontend

Use Node 24 with npm. From apps/web run:

    npm ci
    npm run dev

To build a standalone, offline file, run:

    npm run build
    npm run portable

Open apps/web/test-results/VoyagerAI.html directly. The browser needs no API credentials. Never place private reports in public/ or dist/.

## Get a report from two PDFs

With the existing Phase 24 Python environment and local Phase 26 LFM3 runtime and weights, run from the repository root:

    python -m apps.worker data/regulations/input.pdf data/policies/input.pdf review-001

Use a unique run ID. In the viewer choose **Open report** and select data/runs/review-001/review.json. The file remains in browser memory until replacement or reload. Do not use confidential sources in this development build. Imported reports contain quoted fragments only. The viewer cannot verify the source PDF from the JSON alone. Inspect the complete source separately before using any proposed change.

## Reproduce the saved examples

The nine guarded Phase 28 examples are checked in as apps/web/public/examples.json. Only run the exporter from the pinned Phase 28 archive directory, with this checkout first on PYTHONPATH. Use python -P -m apps.worker.export_samples. The exporter verifies the frozen fixture hashes and metadata. It does not send any model requests. Review any changes before committing generated data.

## Tests and preview settings

Run npm test in apps/web. After build and portable, run npm run test:browser with desktop Chrome installed. The tests start a short-lived local preview on port 4188. Set CHROME_CHANNEL to msedge to use Edge. They cover seven viewport sizes, citation navigation, filtering, JSON round trip, invalid files, offline mode and replay.

For an eligible personal preview, use apps/web as the Vercel project root, Vite as the framework and dist as output. No environment variables are needed. The site includes public samples. Treat any deployment as public until access controls are configured. No Vercel project or Cloudflare resource is provisioned by this change.
