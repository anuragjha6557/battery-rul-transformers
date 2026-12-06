# ADR-0026: Phase 4 preview: a separate Space with iTransformer + relative features + V2

- **Status:** Accepted (2026-12-05), owner decision.
- **Branch:** `phase-4-coherence`. The live Space, API and `main` are unchanged.

## Context
ADR-0025's pre-registered rule ranked LightGBM with cell-relative features first and found no V2 candidate eligible. The owner chose to present option 2 for the interview story:
- iTransformer with relative features, the most robust to a new battery batch (best Toyota test2 forecast and RUL of all candidates);
- plus V2 smoothing, which makes the three outputs consistent and steady.

The owner asked for the complete dashboards and results, kept separate from the live ones.

## Decision
- **Models:** `scripts/train_deploy_phase4.py`.
  - The `field_rel` iTransformer recipe, seed 0, on the demo folds (NASA B0018, CALCE CS2_38, Toyota official split), with cross-fit sub-models.
  - The V2 settings and the coherent CQR corrections are fitted on the deployed sub-models' own inner-validation predictions:

    | | SOH α | Anchor τ | EOL α |
    |---|---|---|---|
    | NASA | 0.3 | 100 | 0.1 |
    | CALCE | 0.1 | ∞ | 0.1 |
    | Toyota | 0.2 | 10 | 0.1 |

- **Export:** `scripts/export_onnx_phase4.py` writes graphs with a dynamic batch axis, so every origin is scored in one call. ONNX matches torch to within 4.1e-6.
- **Browser:**
  - `web_phase4/phase4.mjs` is a JS port of the relative features and V2. It matches Python on 9/9 vectors (`tests/web_phase4/test_phase4.mjs`).
  - `web_phase4/app4.mjs` runs the live model and the Phase 4 model side by side.
- **Space:** `anurag6557/battery-rul-phase4` (static, new). Published by `scripts/push_phase4_space.py`. Pages:
  - `index.html`: dashboard, live vs Phase 4 toggle, demo cells and uploads;
  - `showcase.html`: diagnosis → fixes → result → how it was chosen → limits;
  - `trajectories.html`: every cycle of the 8 held-out cells.

  Data and figures come from `scripts/make_phase4_site.py`.
- **Local API:** `battery_rul.serve.phase4_app` serves the same comparison. With `MODEL_DIR=artifacts/web/phase4` its "coherent" view is the Phase 4 V2 model.

## Evidence (held-out demo cells; live → Phase 4 V2)
| | NASA | CALCE | Toyota test1 | Toyota test2 |
|---|---|---|---|---|
| SOH now RMSE (% SOH) | 4.87 → 2.91 | 3.21 → 2.43 | 1.02 → 1.00 | 1.57 → 1.70 |
| Forecast h50 RMSE | 5.11 → 3.91 | 5.26 → 3.80 | 1.32 → 1.25 | 1.93 → 1.17 |
| RUL MAE (cycles) | 9.9 → 9.3 | 61.0 → 46.9 | 54.0 → 59.8 | 143.5 → 118.0 |
| Estimate → forecast jump | 3.08 → 0.37 | 2.04 → 0.18 | 0.68 → 0.04 | 0.99 → 0.03 |

Source: `web_phase4/data/showcase.json` ("deployed"), with the same per-cell definitions as `scripts/field_coherence.py`.

Per cell, every-cycle results are mixed (`web_phase4/data/cells.json`):
- V2 cuts RUL jitter 3.7–11× on all 8 cells (vs Phase 4 before smoothing).
- Phase 4 RUL is worse than the live model on some Toyota cells (b3c28, b1c2, b2c1).

The showcase and trajectories pages show both.

## Consequences
- The preview is honest about selection: the pages state the pre-registered ranking and the strict V2 verdict next to the owner's choice.
- Merging Phase 4 into `main` or replacing the live Space remains a separate decision.
