# ADR-0024: Field diagnostics and coherent, smooth field outputs

- **Status:** Accepted (2026-12-05). Stage B verdict under the pre-registered rule: **not adopted**. The rule was committed (903cf82) before any Stage B result was computed.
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

## Outcome

### Stage B: coherent outputs, not adopted
Source: `scripts/field_coherence.py` → `reports/tables/field_coherence.md`. iTransformer, raw → coherent, mean over cells and seeds:

| | NASA | CALCE | Toyota test1 | Toyota test2 |
|---|---|---|---|---|
| F-A RMSE (% SOH) | 4.59 → 3.91 | 3.28 → 2.96 | 1.06 → 1.00 | 1.55 → 1.55 |
| F-B h50 RMSE | 5.82 → 6.53 | 3.96 → 3.35 | 1.26 → 1.32 | 1.90 → 1.83 |
| RUL MAE (cycles) | 15.1 → 19.5 | 50.6 → 49.2 | 55.8 → 60.2 | 145.9 → 148.5 |
| gap: estimate vs 1-cycle forecast | 2.83 → 0.31 | 1.75 → 0.15 | 0.67 → 0.05 | 0.93 → 0.04 |
| real 1-cycle SOH change | 0.55 | 0.33 | 0.05 | 0.02 |
| SOH jitter | 1.92 → 0.64 | 1.04 → 0.37 | 0.35 → 0.08 | 0.25 → 0.06 |
| RUL jitter (cycles per cycle) | 3.8 → 1.7 | 8.5 → 1.2 | 14.8 → 1.6 | 14.9 → 2.5 |

**Failed conditions:**
- **RUL MAE worse:** Toyota test1 +4.4 cycles [CI +2.2, +7.0], test2 +2.7; NASA +29 %.
- **NASA:** forecast h50 +12 %; RUL coverage 0.86 → 0.81.
- **Toyota test2:** gap 0.035 vs a real step of 0.021; RUL jitter 2.48 > 2.

All other conditions passed. B1 (smoothing) improves F-A everywhere and cuts jitter 3–4×, with coverage unchanged.

**Why RUL got worse (descriptive).** Where the 80 % crossing of the anchored forecast replaces the RUL head, its error is much higher (Toyota test1: 34 vs 21 cycles; NASA 22 vs 15).

**Follow-up hypothesis (not pre-registered here, so not adopted).** Smoothing only the RUL head's predicted EOL cycle, with no crossing, gives a slightly lower MAE everywhere (NASA 15.0, CALCE 49.9, Toyota 55.3 / 145.5 vs raw 15.1 / 50.6 / 55.8 / 145.9). This needs its own pre-registered test.

**Correction to the review.** With masked targets excluded, the real one-cycle SOH change on Toyota test1 is about 0.05 % (not 0.25 %, which included invalid targets). The raw estimate-forecast gap (0.67 %) is therefore about 13× the real change.

### Stage A: diagnostics
Sources: `scripts/field_diagnostics.py` → `field_diag_signals.md`, `field_diag_errors.md`; `scripts/field_learning_curve.py` → `field_lc.md`; `scripts/field_shap.py` → `field_diag_shap.md`.
- **Signals are clean and strongly health-related on NASA and CALCE.**
  - The window ΔQ/Δt, the 15 Q(V) points and the ICA height have noise-to-trend ≤ 0.05 and within-cell Spearman ρ with SOH ≈ 0.97–0.99 (all cells, same sign).
  - The 3–5 % SOH errors therefore come from the signal→SOH mapping differing between cells (3 training cells), not from input noise.
  - Next lever: features expressed relative to each cell's own early cycles.
- **Toyota:**
  - Relaxation voltage is the cleanest, most consistent signal (ρ = −1.00 in every cell). Window ΔQ is weaker (ρ −0.69, IQR 0.67).
  - Under the test2 batch shift, `fld_relax_dv` (−2.9 SD), `ir_ohm` (−2.7), the charge temperatures (+2.1/+2.7) and `fld_relax_v0` (+1.4) move strongly. `fld_relax_v1` moves least (+0.45).
- **What LightGBM relies on (A2, SHAP on held-out cells):**
  - **Toyota:** `fld_relax_v1` carries 45 % (test1) and 39 % (test2) of the attribution, and age features (log age, cycle count) about 24 %.
  - **NASA/CALCE:** the charge-curve features (Q(V) points, ICA peak, window ΔQ) and resistance.

  This agrees with A1: the model already leans on the most shift-robust Toyota signal.
- **Error structure.** Fast prediction movement explains 17–23 % of the iTransformer's F-A MSE on NASA, CALCE and Toyota test1, and 3 % on test2 (LSTM ≈ 1 %, LightGBM 1–4 %). The dominant error is slow and systematic, so smoothing alone cannot close the gap.
- **Learning curve (Toyota, F-A RMSE % SOH, 10 → 20 → 41 cells):**
  - test1: iTransformer 2.25 → 1.63 → 1.10; LightGBM 1.33 → 1.30 → 0.98; LSTM 1.39 → 1.38 → 1.30.
  - test2: iTransformer 2.09 → 1.87 → 1.59; LightGBM 1.75 → 2.03 → 2.52; LSTM 2.12 → 2.33 → 2.16.
  - **In-distribution, more cells help, the iTransformer most (it is the most data-hungry).** At 10–20 cells LightGBM is best.
  - **Under the batch shift, more cells of the training batches do not help LightGBM or LSTM.** Shift robustness needs batch diversity, not volume.

## Consequences
- The deployed models, the Space and the API are unchanged (branch only).
- **Next experiments (each to be pre-registered):**
  1. smoothed RUL head (EOL-cycle EMA) plus B1/B2, without RUL-from-forecast;
  2. self-referenced field features (relative to each cell's first cycles);
  3. shift-robust signal subset / batch-aware calibration for test2.
