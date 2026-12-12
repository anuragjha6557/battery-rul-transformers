# ADR-0027: One joint field model for SOH now, forecast and RUL

- **Status:** Rejected (2026-12-11): NOT ADOPTED under the pre-registered rule. The pre-registration was committed (9140e44) before any joint-model code ran; the Evidence section was added afterwards.
- **Branch:** `phase-5-joint` (from `phase-4-coherence`). `main`, the live API/Space and the Phase 4 Space are unchanged.

## Context
The field outputs come from three independently trained networks per protocol. Their disagreement is the problem found in ADR-0024; V2 (ADR-0025) patches it after the fact. A single network with one shared encoder and linked outputs makes the outputs consistent by construction, and should cost less compute.

## Decision (definitions fixed here)
- **Model `joint_itransformer`:** the field iTransformer (variate tokens, mean readout, the `field_rel` / `field_curve_rel` cell-relative inputs of ADR-0025). The architecture and optimiser parameters are the iTransformer **forecast**-task tuned parameters. One output layer gives three parts:
  - **SOH now:** 5 quantiles of SOH_k, learned as SOH minus the training mean SOH.
  - **Forecast:** 5 quantiles of Δ_h = SOH_(k+h) − SOH_k for each horizon. The reported forecast is `SOH_now_median + Δ_h`, so the forecast starts from the estimate by construction.
  - **RUL:** 5 quantiles of RUL / (median training RUL).
- **Inputs:** one shared lookback per protocol: NASA 64, CALCE 32, Toyota 32. One sample = one origin with all three targets aligned; RUL is masked after EOL.
- **Loss:** the mean pinball loss of each part (three parts, equal weight) + λ · consistency.
  - The consistency term acts on the medians, with indicators from detached predictions; units are cycles / (median training RUL):
    - `relu(RUL − h)` where the forecast at h is below 80 %;
    - `relu(h − RUL)` where the forecast at h is at or above 80 %;
    - `relu(RUL)` where SOH now is below 80 %.
  - **λ ∈ {0, 0.1, 1}**, chosen per protocol on seed 0's cross-fit **inner-validation** predictions. The criterion is the lowest mean rank over (F-A RMSE, F-B h50 RMSE, RUL MAE); ties go to the larger λ.
- **Training:** the shared `NeuralModel` procedure (Adam, early stopping on the inner cell, gradient clip 1.0, quantile rearrangement). Cross-fit members and folds as in ADR-0025; seeds 0–2 at the chosen λ; MLflow experiment `field_joint`.
- **Evaluation:** per-task prediction frames scored by `scripts/field_coherence.py` (raw columns: no post-processing), with per-horizon CQR from inner validation, as for every other candidate.

**Adoption rule** (joint raw vs ADR-0025 option 2, iTransformer-relative + V2, seeds 0–2, the same test cells):
1. **Accuracy:** F-A RMSE, F-B h50 RMSE and RUL MAE not worse. Toyota test1 and test2: paired cluster-bootstrap CI lower bound ≤ 0. NASA/CALCE: mean ≤ +5 %.
2. **Coherence:** the estimate → forecast gap is ≤ option 2's on every dataset/split.
3. **Stability:** RUL jitter ≤ 1.2 × option 2's on every dataset/split.
4. **Calibration:** wherever option 2's coverage is within 0.90 ± 0.05, the joint model's is too.

If all pass, the joint model replaces option 2 as the preview's model: one network, no post-processing. Otherwise it is reported, and option 2 stays. Deployment beyond the preview is a separate owner decision.

## Evidence
- **λ choice** (seed 0, inner validation only; `reports/tables/joint_lambda.md`): **λ = 0.1** on all three protocols, best on all three metrics everywhere. λ = 1 over-constrains the model and is worst on every metric.
- **Test cells**, seeds 0–2, joint raw vs option 2 (`reports/tables/joint_vs_option2.md`, per cell in `field_joint.csv`; MLflow experiments `field_joint_l0`, `field_joint_l0.1`, `field_joint_l1`).

  Each cell shows live / option 2 / joint:

  | | CALCE | NASA | Toyota test1 | Toyota test2 |
  |---|---|---|---|---|
  | SOH now RMSE (% SOH) | 3.24 / 2.85 / 3.76 | 4.73 / 3.42 / 6.72 | 1.02 / 1.05 / 1.51 | 1.54 / 1.69 / **1.39** |
  | Forecast h50 RMSE | 3.99 / 3.22 / 4.92 | 5.98 / 6.05 / 8.99 | 1.26 / 1.30 / 1.79 | 1.89 / 1.36 / 1.78 |
  | RUL MAE (cycles) | 47.6 / 48.5 / 50.5 | 15.2 / 18.0 / 20.0 | 55.9 / 60.0 / 62.3 | 148.1 / 115.7 / 123.1 |
  | Estimate → forecast gap | 1.75 / 0.14 / 1.72 | 3.06 / 0.33 / 3.54 | 0.65 / 0.05 / 0.48 | 0.91 / 0.04 / 0.46 |
  | RUL jitter | 8.1 / 1.0 / 12.5 | 3.9 / 1.1 / 3.8 | 14.3 / 2.3 / 30.0 | 14.7 / 3.1 / 30.1 |

- **Verdict: NOT ADOPTED.** 18 of 25 conditions fail. The joint model fails on coherence and stability on every split, and on most accuracy conditions.
- **Positives:**
  - Toyota test2 SOH now is better (paired CI [−0.35, −0.24]).
  - 90 % coverage is closer to nominal on the shifted splits (Toyota test2 SOH now 0.95 vs 0.80).
  - Training costs about a quarter of the three separate networks (e.g. Toyota 160 s vs 830 s per unit).

## Why it failed
- **The forecast is anchored to the estimate by construction, but the gap is |Δ₁|, the model's own predicted one-cycle change.** Learned from noisy labels (NASA/CALCE capacity regeneration, Toyota measurement noise), Δ₁ is several points on small datasets. The construction removes the disagreement *between networks*, not the noise *within* one.
- **The shared encoder trades the three tasks against each other.** One early-stopping point, one capacity budget and the forecast-tuned hyperparameters are a worse fit for SOH now and RUL than the per-task tuned models.
- **The consistency penalty acts on medians only and is weak at λ = 0.1.** A larger λ (1) made every metric worse.

## Consequences
- Option 2 (iTransformer-rel + V2, ADR-0026) stays the Phase 4 preview model. Nothing deployed changes.
- **Interview point:** "consistent by construction" was tested and lost to post-hoc temporal smoothing. Coherence needs *temporal* regularisation (smoothing across origins); a shared head linking outputs at the same origin is not enough.
- **Not tried** (would need a new pre-registration): a temporal-smoothness loss across consecutive origins, task-specific tuning of the joint model, and loss weights per task.
