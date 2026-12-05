# ADR-0024: Field diagnostics and coherent, smooth field outputs

- **Status:** Proposed, pre-registered (2026-12-05). This file is committed before any Stage B result is computed; the Outcome section is added afterwards.
- **Branch:** `phase-4-coherence`. Nothing here changes `main`, the HF Space or the AWS API until the owner decides.

## Context
An interviewer-style review of the deployed field models (ADR-0022) found two problems:
- **The outputs disagree.** "SOH now" (F-A), the forecast (F-B) and RUL (F-C) are three independently trained heads.
  - On Toyota test1 the iTransformer's 1-cycle forecast is 0.67 % SOH from its own estimate, while the real one-cycle change is 0.25 %.
- **The outputs jitter.** The iTransformer's RUL moves about 15 cycles per cycle beyond the true change (LSTM 1.8).

A causal EMA of stored estimates reduced jitter 3.6× without hurting error, so much of this is variance.

## Options
1. **A state-space filter (Kalman or particle).** Excluded by the owner.
2. **Retrain a joint multi-task model.** Costly; first test whether post-processing is enough.
3. **Post-hoc coherence and causal smoothing** (chosen), with every choice made on inner-validation predictions only.

## Decision (definitions are fixed here)
All quantities are per model, dataset, split and cell, from the `field_final` runs (`predictions.parquet` for test, `inner_val_predictions.parquet` for choices). `x_k` is the F-A point estimate at origin cycle `k`, and `F(k, h)` is the F-B point forecast for `k + h`.

- **B1. Smoothed estimate.** `s_k = α x_k + (1 − α) s_{k−1}` over consecutive origins of a cell (causal), with `s_first = x_first`.
  - α ∈ {1, 0.5, 0.3, 0.2, 0.1}, chosen per dataset × model as the minimum of inner-validation RMSE.
  - Interval: the raw interval shifted by `s_k − x_k`, then one CQR correction (α_CQR = 0.1) refit on the shifted inner-validation predictions.
- **B2. Anchored forecast.** `A(k, h) = s_k + (F(k, h) − F(k, h₁)) + g_k · h₁`, where:
  - `h₁` is the smallest horizon;
  - `g_k = (F(k, h₂) − F(k, h₁)) / (h₂ − h₁)` is the head's own slope over its first two horizons.

  So `A(k, h₁) = s_k + g_k · h₁` starts at the smoothed estimate. Quantiles shift by the same offset; per-horizon CQR is refit on anchored inner-validation predictions.
- **B3. Consistent RUL.**
  - `R⁰_k` = the cycles until the anchored median path `{(0, s_k), (h, A(k, h))}` first crosses 0.80 (linear interpolation).
  - If it does not cross within the largest horizon `H`, `R⁰_k = max(RUL head_k, H)`. If `s_k < 0.80`, `R⁰_k = 0`.
  - The predicted EOL cycle `e_k = k + R⁰_k` is smoothed with the same causal EMA (α' from the same grid, chosen on inner-validation RUL MAE), and `R_k = max(ẽ_k − k, 0)`.
  - Interval: the RUL head's interval shifted by `R_k − RUL head_k`, then CQR refit on inner validation.

**Metrics:**
- RMSE (F-A, % SOH); RMSE at h = 50 (F-B); MAE (RUL, cycles);
- coverage and useful share at α_CQR = 0.1;
- **gap** = mean |forecast at h₁ − estimate at k| (% SOH), raw: `|F(k, h₁) − x_k|`, coherent: `|A(k, h₁) − s_k|`;
- **real step** = mean |y(k + h₁) − y(k)| of the measured SOH;
- **jitter** = mean |Δprediction − Δtruth| over consecutive origins (% SOH for F-A, cycles for RUL).

**Pre-registered adoption rule** (applied to the deployed family, iTransformer; other families are reported):
1. **Coherence:** coherent gap ≤ real step, on Toyota test1 and test2 and on each NASA/CALCE cell.
2. **Stability:** coherent RUL jitter ≤ 2 cycles per cycle on Toyota test1 and test2; on NASA/CALCE, below raw in 4/4 cells.
3. **Accuracy:**
   - **Toyota:** for F-A RMSE, F-B h50 RMSE and RUL MAE, the paired difference (coherent − raw) has a 95 % cluster-bootstrap CI whose lower bound is ≤ 0.
   - **NASA/CALCE:** the mean difference is ≤ +5 % of raw.
4. **Calibration:** wherever raw coverage is within 0.90 ± 0.05, coherent coverage stays within it.

"Adopted" means the serving code on the branch uses the coherent path. Deployment is a separate owner decision.

## Stage A diagnostics (descriptive, no adoption rule)
- **A1:** signal noise-to-trend ratio, cross-cell ρ spread, Toyota batch drift.
- **A2:** LightGBM SHAP importance.
- **A3:** bias vs variance per cell.
- **A4 learning curve:** Toyota, 10 / 20 / 41 training cells, F-A and F-B, LightGBM / LSTM / iTransformer, 3 seeds; nested subsets drawn per seed; logged to MLflow experiment `field_lc`.

## Evidence
To be added after the runs (Outcome).
