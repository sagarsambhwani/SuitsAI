# Phase 31A — Selected Evaluation Pairs, Difficult PDFs & Blind Holdout

Source manifest: `b36f71b:benchmark/phase23/sources.json` (60 public PDFs: 20 `rbi`, 30 `older`, 10 `later`).

## 1. Three Matched Regulation–Policy Pairs (LLM-Free + Full Pipeline)

| Pair | Rule (`rbi`) | Policy (Bank) | Topic | Structure / Numbering | Prior Exposure |
|---|---|---|---|---|---|
| **Pair 1** | `0ed790586208.pdf` (`RBI/DPSS/2026-27/484`, 9p, Dec 2026) — *Digital Payments – Customer Protection Directions, 2026* | `6132acb3ef34.pdf` (Nainital Bank, 15p, Mar 2024, `OPR/CRP/1.4`) — *Customer Compensation Policy v1.4* | Digital payments / failed-transaction protection & compensation | Decimal `1.1`, `2.1` + ToC vs. repeating metadata header table on every page | **Both UNSEEN** |
| **Pair 2** | `8ed427e18c04.pdf` (`RBI/DOR/2026-27/339`, 13p, Dec 2026) — *Commercial Banks – Governance (2nd Amendment) Directions, 2026* | `048d4ab70e8f.pdf` (Union Bank of India, 69p, Mar 2025) — *Disclosure Policy 2025-26* | Governance, compliance risk & disclosures | Amendment sub-paragraphs `(2a)`, `(1b)`, bilingual header vs. **69-page** policy with ToC & tables | **Both UNSEEN** |
| **Pair 3** | `198461dac1f0.pdf` (`RBI/2026-27/167`, 14p, Jun 2026) — *EBT Liability (3rd Amendment) Directions, 2026* | `a237106721d1.pdf` (Nainital Bank, 14p, Jul 2026) — *Customer Protection Policy – Unauthorised EBTs* | Unauthorised EBT liability | `76A`–`76V` + `Annex II` vs. nested ToC (`4: Policy → 1. ...`) at a **different bank** | Rule **seen** (regression); Policy **UNSEEN** |

## 2. Two Scanned / Difficult PDFs (Reconstruction & OCR Audit Only)

| Tag | File | Pages | Raw `nonws` chars | Why Selected |
|---|---|---:|---:|---|
| `scan_pure` | `8a36b5164927.pdf` (`Compensation-Policy-2023-24.pdf`) | 18 | **0** | Pure scanned image-only PDF (`18/18` image pages, 0 embedded text). |
| `scan_hybrid` | `958e1a7a4199.pdf` (`materialitypolicy-05-10.pdf`) | 43 | 41,890 | Hybrid digital + scanned (`24/43` low-text image pages). |

## 3. Reserved Unseen PDFs (Held Out for Future Blind Testing)

Not read, parsed, or inspected beyond manifest titles/counts in Phase 31A:
- **RBI:** `f01ba245d36e.pdf`, `47815258a39e.pdf`, `ccce2a7ba209.pdf`, `a31e2f0fbcb6.pdf`, `4925403d6ef2.pdf`, `54baf0b1c4fb.pdf`, `52dfb4ad0c47.pdf`, `f9da376134b3.pdf`, `9e478b60b3d8.pdf`, `4d6aa3b02d5a.pdf`, `f0b97775081c.pdf`, `684d58cc3666.pdf`, `46c50a673b43.pdf`, `fe14811c60b5.pdf`, `84392050a38d.pdf`, `88dba0d53a00.pdf`
- **Banks:** `2f425c9673fe.pdf`, `461adb692392.pdf`, `b068cd5e86bf.pdf`, `88aab3163ae9.pdf`, `83d6d8bd71dd.pdf`, `1424023edb71.pdf`, `b4de79ffaebf.pdf`, `21f6e37be510.pdf`, `010edd44a648.pdf`, `ee9fe766c8a6.pdf`, `2656f8d18ccb.pdf`, `64010e2ab976.pdf`, `affe56ffb268.pdf`, `b76031083825.pdf`, `9e1984e61812.pdf`, `b908d0e7e0ad.pdf`, `3df8daf80ced.pdf`, `9b3ae353af91.pdf`, `75217596bf41.pdf`, `1023144e46a1.pdf`, `28c28ae5e1e5.pdf`, `238ec5394ac5.pdf`, `80f9f7f6ab67.pdf`, `df749cb7f868.pdf`
