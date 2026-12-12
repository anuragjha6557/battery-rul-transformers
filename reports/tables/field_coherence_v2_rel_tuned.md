# ADR-0024 Stage B: raw heads vs coherent outputs (field_final, test cells)


## calce test

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| calce | itransformer | 3.12 → **2.91** | 3.51 → **3.00** | 47.10 → **46.92** | 1.54 → **0.13** | 0.87 → **0.35** | 8.71 → **0.83** | 0.93 → **0.93** | 0.90 → **0.92** | 0.65 → **0.65** | 0.03 → **0.04** | 0.33 | 0.1 / 0.1 |

## nasa test

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nasa | itransformer | 3.57 → **3.20** | 5.37 → **5.09** | 19.96 → **20.15** | 2.70 → **0.26** | 1.55 → **0.59** | 3.00 → **0.95** | 0.86 → **0.84** | 0.81 → **0.81** | 0.88 → **0.90** | 0.00 → **0.00** | 0.55 | 0.3 / 0.1 |

## toyota test1

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| toyota | itransformer | 0.96 → **0.87** | 1.07 → **1.07** | 54.20 → **50.72** | 0.56 → **0.03** | 0.32 → **0.08** | 23.32 → **2.34** | 0.92 → **0.92** | 0.90 → **0.90** | 0.98 → **0.98** | 0.86 → **0.87** | 0.05 | 0.2 / 0.1 |

## toyota test2

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| toyota | itransformer | 1.27 → **1.30** | 1.07 → **1.10** | 116.28 → **111.51** | 0.61 → **0.02** | 0.22 → **0.05** | 24.49 → **3.47** | 0.88 → **0.86** | 0.84 → **0.83** | 0.89 → **0.89** | 0.95 → **0.95** | 0.02 | 0.2 / 0.1 |

# ADR-0024 adoption rule (itransformer)

| condition | split | result | pass |
|---|---|---|---|
| 1 gap ≤ real step | calce test | 0.125 vs 0.334 (cells ok 4/4) | yes |
| 2 RUL jitter below raw | calce test | 4/4 cells | yes |
| 3 F-A RMSE ≤ +5 % | calce test | 3.12 → 2.91 (-6.8 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | calce test | 3.51 → 3.00 (-14.7 %) | yes |
| 3 RUL MAE ≤ +5 % | calce test | 47.10 → 46.92 (-0.4 %) | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | calce test | 0.927 → 0.930 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | calce test | 0.902 → 0.919 | yes |
| 1 gap ≤ real step | nasa test | 0.258 vs 0.548 (cells ok 4/4) | yes |
| 2 RUL jitter below raw | nasa test | 4/4 cells | yes |
| 3 F-A RMSE ≤ +5 % | nasa test | 3.57 → 3.20 (-10.5 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | nasa test | 5.37 → 5.09 (-5.1 %) | yes |
| 3 RUL MAE ≤ +5 % | nasa test | 19.96 → 20.15 (+0.9 %) | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | nasa test | 0.859 → 0.837 | **no** |
| 4 RUL coverage stays in 0.90 ± 0.05 | nasa test | 0.885 → 0.898 | yes |
| 1 gap ≤ real step | toyota test1 | 0.035 vs 0.053 (cells ok 39/43) | yes |
| 2 RUL jitter ≤ 2 | toyota test1 | 2.34 (raw 23.32) | **no** |
| 3 F-A RMSE not worse | toyota test1 | Δ -0.087 [-0.116, -0.053] | yes |
| 3 F-B RMSE h50 not worse | toyota test1 | Δ +0.001 [-0.020, +0.022] | yes |
| 3 RUL MAE not worse | toyota test1 | Δ -3.478 [-5.584, -1.649] | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | toyota test1 | 0.920 → 0.919 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | toyota test1 | 0.899 → 0.896 | yes |
| 1 gap ≤ real step | toyota test2 | 0.019 vs 0.021 (cells ok 30/40) | yes |
| 2 RUL jitter ≤ 2 | toyota test2 | 3.47 (raw 24.49) | **no** |
| 3 F-A RMSE not worse | toyota test2 | Δ +0.029 [+0.018, +0.039] | **no** |
| 3 F-B RMSE h50 not worse | toyota test2 | Δ +0.027 [+0.014, +0.042] | **no** |
| 3 RUL MAE not worse | toyota test2 | Δ -4.773 [-6.614, -3.008] | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | toyota test2 | 0.881 → 0.860 | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | toyota test2 | 0.890 → 0.887 | yes |

**Verdict: NOT ADOPTED** (all conditions must pass).
