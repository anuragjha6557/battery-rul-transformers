# ADR-0027: One joint field model for SOH now, forecast and RUL

- **Status:** Proposed, pre-registered (2026-12-11). Committed before any joint-model code is run or result computed; the Outcome section is added afterwards.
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
To be added after the runs (Outcome).
