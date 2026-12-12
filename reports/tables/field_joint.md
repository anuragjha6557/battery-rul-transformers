# ADR-0024 Stage B: raw heads vs coherent outputs (field_final, test cells)


## calce test

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| calce | joint_itransformer | 3.76 → **3.32** | 4.92 → **4.72** | 50.52 → **49.16** | 1.72 → **0.28** | 1.85 → **0.41** | 12.52 → **1.38** | 0.93 → **0.92** | 0.93 → **0.92** | 0.77 → **0.77** | 0.01 → **0.01** | 0.33 | 0.1 / 0.1 |

## nasa test

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nasa | joint_itransformer | 6.72 → **5.15** | 8.99 → **8.84** | 20.03 → **21.37** | 3.54 → **0.64** | 3.24 → **0.59** | 3.80 → **1.22** | 0.91 → **0.90** | 0.87 → **0.86** | 0.85 → **0.87** | 0.00 → **0.00** | 0.55 | 0.1 / 0.1 |

## toyota test1

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| toyota | joint_itransformer | 1.51 → **1.27** | 1.79 → **1.72** | 62.33 → **57.58** | 0.48 → **0.08** | 0.56 → **0.07** | 30.00 → **2.86** | 0.96 → **0.96** | 0.93 → **0.93** | 0.98 → **0.98** | 0.52 → **0.56** | 0.05 | 0.1 / 0.1 |

## toyota test2

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| toyota | joint_itransformer | 1.39 → **1.38** | 1.78 → **1.70** | 123.05 → **116.57** | 0.46 → **0.09** | 0.43 → **0.05** | 30.12 → **4.36** | 0.95 → **0.94** | 0.90 → **0.89** | 0.89 → **0.89** | 0.66 → **0.69** | 0.02 | 0.1 / 0.1 |

# ADR-0024 adoption rule (joint_itransformer)

| condition | split | result | pass |
|---|---|---|---|
| 1 gap ≤ real step | calce test | 0.283 vs 0.334 (cells ok 4/4) | yes |
| 2 RUL jitter below raw | calce test | 4/4 cells | yes |
| 3 F-A RMSE ≤ +5 % | calce test | 3.76 → 3.32 (-11.7 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | calce test | 4.92 → 4.72 (-4.0 %) | yes |
| 3 RUL MAE ≤ +5 % | calce test | 50.52 → 49.16 (-2.7 %) | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | calce test | 0.926 → 0.921 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | calce test | 0.929 → 0.924 | yes |
| 1 gap ≤ real step | nasa test | 0.638 vs 0.548 (cells ok 2/4) | **no** |
| 2 RUL jitter below raw | nasa test | 4/4 cells | yes |
| 3 F-A RMSE ≤ +5 % | nasa test | 6.72 → 5.15 (-23.4 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | nasa test | 8.99 → 8.84 (-1.7 %) | yes |
| 3 RUL MAE ≤ +5 % | nasa test | 20.03 → 21.37 (+6.7 %) | **no** |
| 4 F-A coverage stays in 0.90 ± 0.05 | nasa test | 0.914 → 0.898 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | nasa test | 0.873 → 0.863 | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | nasa test | 0.853 → 0.865 | yes |
| 1 gap ≤ real step | toyota test1 | 0.085 vs 0.053 (cells ok 5/43) | **no** |
| 2 RUL jitter ≤ 2 | toyota test1 | 2.86 (raw 30.00) | **no** |
| 3 F-A RMSE not worse | toyota test1 | Δ -0.241 [-0.302, -0.175] | yes |
| 3 F-B RMSE h50 not worse | toyota test1 | Δ -0.074 [-0.105, -0.034] | yes |
| 3 RUL MAE not worse | toyota test1 | Δ -4.745 [-6.685, -2.849] | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | toyota test1 | 0.931 → 0.926 | yes |
| 1 gap ≤ real step | toyota test2 | 0.092 vs 0.021 (cells ok 0/40) | **no** |
| 2 RUL jitter ≤ 2 | toyota test2 | 4.36 (raw 30.12) | **no** |
| 3 F-A RMSE not worse | toyota test2 | Δ -0.012 [-0.041, +0.017] | yes |
| 3 F-B RMSE h50 not worse | toyota test2 | Δ -0.085 [-0.093, -0.075] | yes |
| 3 RUL MAE not worse | toyota test2 | Δ -6.485 [-8.444, -4.617] | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | toyota test2 | 0.900 → 0.894 | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | toyota test2 | 0.891 → 0.895 | yes |

**Verdict: NOT ADOPTED** (all conditions must pass).
