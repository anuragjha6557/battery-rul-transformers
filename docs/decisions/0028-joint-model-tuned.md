# ADR-0028: Equal-budget tuning of the joint model and the per-task field iTransformers

- **Status:** Proposed, pre-registered (2026-12-12), before any trial runs. The Outcome section is added afterwards.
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
To be added after the runs.
