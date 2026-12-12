# ADR-0028: Equal-budget tuning of the joint model and the per-task field iTransformers

- **Status:** Complete (2026-12-12). Joint model **NOT ADOPTED** (19 of 27 conditions fail). The pre-registration was committed (95ae540) before any trial; the Evidence section was added afterwards.
- **Branch:** `phase-5-joint`. `main`, the live API/Space and the Phase 4 Space are unchanged.

## Context
ADR-0027 rejected the joint model, with a caveat:
- it reused the per-task forecast hyperparameters, while each per-task model had its own;
- every iTransformer setting in use was tuned in the **lab** setting (ADR-0006: `mc` features), never on the field inputs.

The owner asked for a comparison without that caveat. Tuning only the joint model would flip the caveat (field-tuned joint vs lab-tuned per-task). So both sides are tuned the same way.

## Decision
**Protocol:** ADR-0006, unchanged except for the inputs. Script: `scripts/tune_field.py`, journal `optuna/field_journal.log`.
- **Inputs:** field-relative inputs (`field_rel`, Toyota), ADR-0018 cleaning, the runner's own data pipeline (`runner.fold_data`).
- **Folds:** Toyota training cells, inner grouped 5-fold (seed 0), training origins thinned by 4, validation origins all.
- **Search:** 50 trials, TPE (seed 0, constant liar across 4 parallel workers), Hyperband pruning (min resource 20).
- **Search space** (`configs/model/itransformer.yaml`, with lookback ∈ {32, 64, 128}):
  - lr, weight decay, d_model, n_heads, n_layers, dropout;
  - the joint study also tunes λ ∈ {0, 0.03, 0.1, 0.3, 1}.

**Studies:**
1. `field_itransformer__soh`, `__forecast`, `__rul`. Objectives as in ADR-0006: SOH RMSE, h50 RMSE, RUL MAE (mean over folds).
2. `field_joint_itransformer__joint`, run after (1). Objective = mean over the three tasks of (task metric ÷ the best value of that task's study (1)), on the same folds. A value < 1 means the joint model beats the tuned per-task models on average.

**Model change:** the joint model's validation loss (early stopping and pruning) is the pinball loss only. The consistency penalty is a training regulariser. Otherwise pruning would compare losses on different scales across λ.

**Lookbacks:**
- Toyota uses the tuned lookback.
- NASA and CALCE keep their protocol lookbacks for every model (NASA 64, CALCE 32), as tuning is Toyota-only for all models (ADR-0006).
- Other parameters, including λ, carry over to NASA/CALCE (ADR-0006 practice).

**Evaluation** (seeds 0–2, the ADR-0025 folds; MLflow `field_rel_tuned` and `field_joint_tuned`):
- **Option 2-tuned:** per-task models retrained with (1), then V2 (`field_coherence.py --variant v2`).
- **Joint-tuned:** retrained with (2), raw outputs.
- **Adoption rule:** ADR-0027's four conditions, joint-tuned raw vs option 2-tuned V2. The old (lab-tuned) option 2 is reported for context.

## Evidence
**Tuning** (`configs/tuned/field_*.yaml`; journal `optuna/field_journal.log`): 50 trials per study, 41–44 pruned (Hyperband, as in ADR-0006).

| Study | Best inner-CV value | Chosen |
|---|---|---|
| per-task SOH now | 1.23 % SOH RMSE | d 128, 1 layer, L 32 |
| per-task forecast | 1.04 % SOH RMSE (h50) | d 32, 1 layer, L 128 |
| per-task RUL | 92.0 cycles MAE | d 32, 3 layers, L 32 |
| joint | **1.31** (SOH 1.51, h50 1.74, RUL 94.3) | d 64, 1 layer, L 64, **λ = 0** |

Before any test cell, the tuned joint model is on average 31 % worse than the tuned per-task models. The three tasks pick different architectures, which one shared encoder cannot match. Tuning chose λ = 0: the consistency penalty never helped.

**Test cells** (seeds 0–2; `reports/tables/joint_vs_option2_tuned.md`; per cell in `field_joint_tuned.csv` and `field_coherence_v2_rel_tuned.csv`; MLflow `field_rel_tuned`, `field_joint_tuned`). Each cell: live / option 2 (lab-tuned) / **option 2 re-tuned** / joint tuned:

| | CALCE | NASA | Toyota test1 | Toyota test2 |
|---|---|---|---|---|
| SOH now RMSE | 3.24 / 2.85 / **2.91** / 3.13 | 4.73 / 3.42 / **3.20** / 5.53 | 1.02 / 1.05 / **0.87** / 1.21 | 1.54 / 1.69 / **1.30** / 1.55 |
| Forecast h50 RMSE | 3.99 / 3.22 / **3.00** / 3.93 | 5.98 / 6.05 / **5.09** / 6.67 | 1.26 / 1.30 / **1.08** / 1.57 | 1.89 / 1.36 / **1.10** / 1.55 |
| RUL MAE | 47.6 / 48.5 / **46.9** / 47.4 | 15.2 / 18.0 / **20.1** / 19.1 | 55.9 / 60.0 / **50.7** / 57.3 | 148.1 / 115.7 / **111.5** / 117.5 |
| Estimate → forecast gap | 1.75 / 0.14 / **0.13** / 0.74 | 3.06 / 0.33 / **0.26** / 2.22 | 0.65 / 0.05 / **0.04** / 0.18 | 0.91 / 0.04 / **0.02** / 0.16 |
| RUL jitter | 8.1 / 1.0 / **0.8** / 8.6 | 3.9 / 1.1 / **1.0** / 3.3 | 14.3 / 2.3 / **2.3** / 25.6 | 14.7 / 3.1 / **3.5** / 22.9 |

**Verdict: NOT ADOPTED.**
- Fails coherence and stability on every split.
- Fails accuracy on 10 of 12 conditions.
- Passes RUL on NASA/CALCE and most coverage conditions.
- Tuning improved the joint model over ADR-0027 (e.g. NASA SOH 6.72 → 5.53, gap 3.54 → 2.22), but not enough.

## Consequences
- **The joint-model question is closed without the tuning caveat.** With equal tuning on the same inputs, one network for three tasks loses to three tuned networks plus temporal smoothing.
- **Side finding, not part of the adoption rule:** tuning on the field inputs improves option 2 itself.
  - Better than lab-tuned option 2 on 10 of 12 accuracy cells, e.g. Toyota test1 SOH 1.05 → 0.87, forecast 1.30 → 1.08, RUL 60.0 → 50.7; test2 SOH 1.69 → 1.30.
  - Gap and jitter are equal or better.
  - Exceptions: NASA RUL is worse (18.0 → 20.1) and CALCE SOH now slightly worse (2.85 → 2.91); CALCE RUL coverage drops (0.71 → 0.65).

  Whether to update the Phase 4 preview with the re-tuned option 2 is an owner decision. Nothing deployed has changed.
