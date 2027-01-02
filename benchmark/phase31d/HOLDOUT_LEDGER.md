# Phase 31D — Reconciled Document Exposure Ledger

**Source manifest:** `b36f71b:benchmark/phase23/sources.json` (`60` public PDFs: `20` `rbi`, `30` `older`, `10` `later`).  
**Note:** `F:/NewWorkspace/VoyagerAI-phase23/downloads/docs/` contains `120` PDFs (`60` manifest PDFs + `60` extra non-manifest files excluded from Phase 23 manifest counts).

## Reconciliation: Why 31B Said `40` and 31C Said `41`

| Stage | Count | Explanation |
|---|---:|---|
| Phase 23 manifest total | `60` | `20` `rbi`, `30` `older`, `10` `later` |
| Exposed in Phases `30`–`31B` | `9` | `198461dac1f0`, `774a81f55479`, `0ed790586208`, `6132acb3ef34`, `8ed427e18c04`, `048d4ab70e8f`, `a237106721d1`, `8a36b5164927`, `958e1a7a4199` |
| Truly untouched after Phase 31B | **`51`** | `60 - 9 = 51` |
| Listed in `PAIRS.md` §3 (cited by 31B) | `40` | `PAIRS.md` inadvertently **omitted `11` PDFs** (`10` `older` + `1` `rbi`: `de9cb4a51487.pdf`) |
| Consumed in Phase 31C blind run | `10` | `6` from `PAIRS.md`'s 40 + `4` from the 11 omitted (`17a2de1b5e8c`, `259f02badbbb`, `d540f7cdf79c`, `f373ab6fb68b`) |
| Consumed in Phase 31D | **`0`** | Regression reruns only already-exposed 31B (`8`) + 31C (`10`) PDFs |
| **Remaining untouched holdouts** | **`41`** | `14` `rbi`, `20` `older`, `7` `later` (`34` in `PAIRS.md` + `7` omitted from `PAIRS.md`) |

## Complete 60-PDF Ledger

| File | Group | Pages | Date | In `PAIRS.md` 40? | Status | Phases |
|---|---|---:|---|---|---|---|
| `a237106721d1.pdf` | later | 14 | 20260707 | **no (omitted)** | `exposed_30_31b` | 31A, 31B, 31D_regression |
| `048d4ab70e8f.pdf` | older | 69 | 20250326 | **no (omitted)** | `exposed_30_31b` | 31A, 31B, 31D_regression |
| `6132acb3ef34.pdf` | older | 15 | 20240306 | **no (omitted)** | `exposed_30_31b` | 31A, 31B, 31D_regression |
| `774a81f55479.pdf` | older | 9 | 20230808 | **no (omitted)** | `exposed_30_31b` | 30, 30B, 31P |
| `8a36b5164927.pdf` | older | 18 | 20230418 | **no (omitted)** | `exposed_30_31b` | 31A, 31B, 31D_regression |
| `958e1a7a4199.pdf` | older | 43 | 20250405 | **no (omitted)** | `exposed_30_31b` | 31A, 31B, 31D_regression |
| `0ed790586208.pdf` | rbi | 9 | 20261224 | **no (omitted)** | `exposed_30_31b` | 31A, 31B, 31D_regression |
| `198461dac1f0.pdf` | rbi | 14 | 20260625 | **no (omitted)** | `exposed_30_31b` | 30, 30B, 31P, 31A, 31B, 31D_regression |
| `8ed427e18c04.pdf` | rbi | 13 | 20261223 | **no (omitted)** | `exposed_30_31b` | 31A, 31B, 31D_regression |
| `b908d0e7e0ad.pdf` | later | 7 | 20261027 | yes | `exposed_31c_blind` | 31C_blind, 31D_regression |
| `df749cb7f868.pdf` | later | 65 | 20260602 | yes | `exposed_31c_blind` | 31C_blind, 31D_regression |
| `17a2de1b5e8c.pdf` | older | 10 | 20241221 | **no (omitted)** | `exposed_31c_blind` | 31C_blind, 31D_regression |
| `259f02badbbb.pdf` | older | 12 | 20230304 | **no (omitted)** | `exposed_31c_blind` | 31C_blind, 31D_regression |
| `b76031083825.pdf` | older | 54 | 20250110 | yes | `exposed_31c_blind` | 31C_blind, 31D_regression |
| `d540f7cdf79c.pdf` | older | 5 | 20230103 | **no (omitted)** | `exposed_31c_blind` | 31C_blind, 31D_regression |
| `f373ab6fb68b.pdf` | older | 9 | 20240424 | **no (omitted)** | `exposed_31c_blind` | 31C_blind, 31D_regression |
| `47815258a39e.pdf` | rbi | 10 | 20261210 | yes | `exposed_31c_blind` | 31C_blind, 31D_regression |
| `4d6aa3b02d5a.pdf` | rbi | 22 | 20261222 | yes | `exposed_31c_blind` | 31C_blind, 31D_regression |
| `54baf0b1c4fb.pdf` | rbi | 33 | 20261226 | yes | `exposed_31c_blind` | 31C_blind, 31D_regression |
| `1023144e46a1.pdf` | later | 17 | 20260402 | yes | `untouched_holdout` | — |
| `238ec5394ac5.pdf` | later | 24 | 20260502 | yes | `untouched_holdout` | — |
| `28c28ae5e1e5.pdf` | later | 24 | 20260311 | yes | `untouched_holdout` | — |
| `3df8daf80ced.pdf` | later | 8 | 20260203 | yes | `untouched_holdout` | — |
| `75217596bf41.pdf` | later | 13 | 20260404 | yes | `untouched_holdout` | — |
| `80f9f7f6ab67.pdf` | later | 30 | 20260402 | yes | `untouched_holdout` | — |
| `9b3ae353af91.pdf` | later | 10 | 20260530 | yes | `untouched_holdout` | — |
| `010edd44a648.pdf` | older | 23 | 20240305 | yes | `untouched_holdout` | — |
| `011f336fcd7c.pdf` | older | 4 | 20230103 | **no (omitted)** | `untouched_holdout` | — |
| `0aeee4dfdce5.pdf` | older | 9 | 20250116 | **no (omitted)** | `untouched_holdout` | — |
| `0cf2ee3b6ed5.pdf` | older | 12 | 20250509 | **no (omitted)** | `untouched_holdout` | — |
| `1424023edb71.pdf` | older | 16 | 20240706 | yes | `untouched_holdout` | — |
| `1dd977f91f00.pdf` | older | 6 | 20241105 | **no (omitted)** | `untouched_holdout` | — |
| `21f6e37be510.pdf` | older | 22 | 20251020 | yes | `untouched_holdout` | — |
| `2656f8d18ccb.pdf` | older | 24 | 20241113 | yes | `untouched_holdout` | — |
| `2f425c9673fe.pdf` | older | 16 | 20250407 | yes | `untouched_holdout` | — |
| `40f8e9fefa69.pdf` | older | 14 | 20250407 | **no (omitted)** | `untouched_holdout` | — |
| `431237a21f6b.pdf` | older | 11 | 20230313 | **no (omitted)** | `untouched_holdout` | — |
| `461adb692392.pdf` | older | 18 | 20250424 | yes | `untouched_holdout` | — |
| `64010e2ab976.pdf` | older | 30 | 20230419 | yes | `untouched_holdout` | — |
| `83d6d8bd71dd.pdf` | older | 14 | 20250416 | yes | `untouched_holdout` | — |
| `88aab3163ae9.pdf` | older | 20 | 20250404 | yes | `untouched_holdout` | — |
| `9e1984e61812.pdf` | older | 112 | 20230328 | yes | `untouched_holdout` | — |
| `affe56ffb268.pdf` | older | 35 | 20250116 | yes | `untouched_holdout` | — |
| `b068cd5e86bf.pdf` | older | 18 | 20250218 | yes | `untouched_holdout` | — |
| `b4de79ffaebf.pdf` | older | 14 | 20231207 | yes | `untouched_holdout` | — |
| `ee9fe766c8a6.pdf` | older | 23 | 20250508 | yes | `untouched_holdout` | — |
| `46c50a673b43.pdf` | rbi | 2 | 20261229 | yes | `untouched_holdout` | — |
| `4925403d6ef2.pdf` | rbi | 13 | 20261222 | yes | `untouched_holdout` | — |
| `52dfb4ad0c47.pdf` | rbi | 17 | 20261216 | yes | `untouched_holdout` | — |
| `684d58cc3666.pdf` | rbi | 1 | 20261229 | yes | `untouched_holdout` | — |
| `84392050a38d.pdf` | rbi | 2 | 20261229 | yes | `untouched_holdout` | — |
| `88dba0d53a00.pdf` | rbi | 2 | 20261229 | yes | `untouched_holdout` | — |
| `9e478b60b3d8.pdf` | rbi | 19 | 20261216 | yes | `untouched_holdout` | — |
| `a31e2f0fbcb6.pdf` | rbi | 13 | 20261222 | yes | `untouched_holdout` | — |
| `ccce2a7ba209.pdf` | rbi | 12 | 20261223 | yes | `untouched_holdout` | — |
| `de9cb4a51487.pdf` | rbi | 11 | 20261216 | **no (omitted)** | `untouched_holdout` | — |
| `f01ba245d36e.pdf` | rbi | 15 | 20261224 | yes | `untouched_holdout` | — |
| `f0b97775081c.pdf` | rbi | 12 | 20261223 | yes | `untouched_holdout` | — |
| `f9da376134b3.pdf` | rbi | 18 | 20261216 | yes | `untouched_holdout` | — |
| `fe14811c60b5.pdf` | rbi | 2 | 20261229 | yes | `untouched_holdout` | — |
