# ADR-0025: Choosing the best field version (coherence V2 + cell-relative features)

- **Status:** Proposed, pre-registered (2026-12-05). This file is committed before any code for it is written or any result is computed; the Outcome section is added afterwards.
- **Branch:** `phase-4-coherence`. `main`, the HF Space and the AWS API are unchanged until the owner decides.

## Context
ADR-0024 found three things:
1. The deployed field outputs are incoherent and jittery.
2. The coherent post-processing (V1) fixes that and lowers SOH error, but makes RUL worse (RUL from the forecast's crossing) and NASA forecasts worse (full anchoring carries the estimate's error into the forecast).
3. **Where the error comes from:**
   - On NASA and CALCE the field signals track SOH almost perfectly within each cell (ρ ≈ 0.97–0.99), but the signal→SOH mapping differs between cells.
   - On Toyota test2 several signals shift by 1.4–2.9 SD.

   Both point to cell- or batch-level offsets.

The owner asked for the best possible version, with a post-hoc fix plus one retraining experiment.

## Decision (definitions fixed here)

### V2: coherent post-processing (no training)
Same data and notation as ADR-0024. Every choice is made on inner-validation predictions; CQR is refit on inner validation.
- **B1 (unchanged).** `s_k` = causal EMA of the F-A estimate, α ∈ {1, 0.5, 0.3, 0.2, 0.1} by inner-validation RMSE.
- **B2' decaying anchor.** `A(k, h) = F(k, h) + o_k · exp(−(h − h₁)/τ)`, with `o_k = s_k + g_k·h₁ − F(k, h₁)` (ADR-0024's offset).
  - At `h₁` the forecast starts at the smoothed estimate. At long horizons it returns to the forecast head (τ = ∞ is ADR-0024's full anchoring).
  - τ ∈ {10, 25, 50, 100, ∞}, chosen by inner-validation RMSE averaged over all horizons.
- **B3' RUL.** The RUL head's predicted EOL cycle `k + RUL_head_k` is smoothed with a causal EMA (α' from the same grid, by inner-validation MAE). `R_k = max(ẽ_k − k, 0)`, and `R_k = 0` when `s_k < 0.80`. There is no RUL-from-forecast.
- **Intervals:** shifted with the point, CQR refit on inner validation (as in ADR-0024).
- **Adoption for a candidate:** ADR-0024's four conditions, unchanged:
  1. gap ≤ real step;
  2. RUL jitter ≤ 2 (Toyota) or below raw in 4/4 cells;
  3. accuracy not worse (Toyota: paired-CI lower bound ≤ 0; NASA/CALCE: ≤ +5 %);
  4. coverage kept within 0.90 ± 0.05.

### Retraining arm: cell-relative field features
- **New feature sets `field_rel` / `field_curve_rel`.** The same channels as `field` / `field_curve`. Each signal channel except `cycle_count`, `skipped_cv` and `log_rest_s` is replaced by its difference from the cell's own baseline.
  - The baseline at row `j` is the median of the cell's first `min(j + 1, 10)` values (causal), constant after 10 cycles.
  - Applied after the per-cell forward fill and before the training-cell scaler.
  - **Implementation correction (2026-12-05, before any result):** the baseline is the median of the cell's first `min(c_j, 10)` *valid* values, where `c_j` counts the valid values in rows ≤ `j`. The first implementation counted rows, which left sparse channels (NASA `ir_ohm`, logged every few cycles) all-NaN, and those units failed. Their runs were deleted and rerun.
  - Rationale: SOH is normalised by the cell's own initial capacity, so the inputs are normalised by the cell's own initial state.
- **Runs:** experiments `field_rel_{nasa,calce,toyota}` (MLflow experiment `field_rel`).
  - Exactly the `field_final` recipes (tuned params, lookbacks, cleaning, folds) for iTransformer, LSTM and LightGBM.
  - NASA/CALCE use `field_curve_rel` and Toyota uses `field_rel` (the Stage 1 gate's choice, relativised).
  - Seeds 0, 1, 2; tasks F-A, F-B, F-C.
- **Leakage tests:** the relative channels are causal (perturbing cycles after `k` leaves rows ≤ `k` unchanged), and forbidden columns are still not inputs.

### Selecting the best version
- **Candidates:** family ∈ {iTransformer, LSTM, LightGBM} × features ∈ {absolute (`field_final`, seeds 0–2), relative (`field_rel`, seeds 0–2)} × output ∈ {raw, V2}. V2 is eligible only where it passes its adoption rule for that family and feature set.
- **Score:** mean rank over the 12 headline conditions (F-A RMSE, F-B h50 RMSE, RUL MAE) × (NASA, CALCE, Toyota test1, Toyota test2). Each condition's value is the mean over test cells and seeds 0–2 of the per-cell metric (`scripts/field_coherence.py` definitions).
- **Eligibility:** Toyota test1 F-B h50 coverage within 0.90 ± 0.05.
- **Ties:** V2 over raw, then the simpler family (LightGBM, LSTM, iTransformer), then absolute features.
- **The winner is "the best field version".** It is reported against the deployed model (iTransformer, absolute, raw), with paired cluster-bootstrap CIs on Toyota and k-of-4 cell directions on NASA/CALCE.
- **Deployment of the winner is a separate owner decision.**

## Evidence
To be added after the runs (Outcome).
