# SuitsAI · Pipeline atlas

[Editable Excalidraw canvas](suitsai-pipeline.excalidraw) · [Offline viewer](index.html) · [Current application](https://github.com/sagarsambhwani/SuitsAI/tree/78ebb461b9fd9c201611fb3b5d531d645dba3e51/services/review) · [Phase 24 audit](https://github.com/sagarsambhwani/SuitsAI/blob/71a1087254388bfe96de8cc2765d324e35815971/benchmark/phase24/REPORT.md)

![Current and proposed document pipelines with an RBI table continuation example](01-compare.png)

Open `index.html` locally with the image files beside it. **Function explorer** searches names, purposes, files and imports. Select a dependency to follow it, or use **Referenced by** to trace back. Source links require network access. To edit, open the combined canvas or an individual sheet in Excalidraw.

## Reading order

| Sheets | Coverage |
|---|---|
| 01 | [Comparison and worked example](01-compare.png) |
| 02–04 | [Workspace and routes](02-runtime.png) · [Selection and search](03-evidence.png) · [Model, checks and decision](04-review.png) |
| 05–06 | [Proposed page readers](05-structure.png) · [Proposed link and citation checks](06-links.png) |
| 07–08 | [Independent experiments](07-audit.png) · [Runtime dependencies and contracts](08-dependencies.png) |
| 09–11 | [API](09-index-service.png) · [UI helpers](10-index-browser.png) · [Event handlers](11-index-events.png) |
| 12–13 | [Readers, storage and search](12-index-extraction.png) · [Comparison and human review](13-index-reasoning.png) |
| 14–15 | [Phase 24 readers](14-index-benchmark.png) · [Audit and runners](15-index-verification.png) |
| 16 | [Proposed Phase 25 interfaces](16-index-proposal.png) |

## Scope

The 128 entries include 48 Python functions and methods under `services/review`, 29 JavaScript functions and callbacks, two launch or initialization entries, 23 Phase 24 diagnostic functions, six benchmark entry points and 20 proposed interfaces. Definitions were checked against Python syntax trees and the JavaScript parse tree. Labels for anonymous callbacks describe their purpose. Edges describe project-level dependencies, including registered and conditional handlers. They do not indicate that every path runs on each request. The supplementary call expressions can include nested scopes.

The scope is the local review workflow, its Phase 24 evaluation and the proposed successor. Library internals, test suites, the historical graph platform, unrelated experiments and the static demonstration have no runtime role in this map. The example on the first sheet traces the stored RBI source `0ed79` across pages 3–4. It illustrates a document layout issue and makes no legal or bank-level determination.

**Status** — Solid arrows describe current behavior or completed measurements on the indicated sheet. Dashed arrows and teal outlines mark design proposals. The Phase 25 interfaces are design names. This documentation branch changes no application behavior.
