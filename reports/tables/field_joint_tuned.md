# ADR-0024 Stage B: raw heads vs coherent outputs (field_final, test cells)


## calce test

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| calce | joint_itransformer | 3.13 → **2.84** | 3.93 → **3.67** | 47.43 → **47.22** | 0.74 → **0.15** | 0.90 → **0.36** | 8.56 → **0.88** | 0.92 → **0.92** | 0.93 → **0.93** | 0.64 → **0.63** | 0.00 → **0.00** | 0.33 | 0.1 / 0.1 |

## nasa test

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nasa | joint_itransformer | 5.53 → **4.59** | 6.67 → **6.82** | 19.08 → **20.08** | 2.22 → **0.43** | 1.95 → **0.54** | 3.31 → **1.13** | 0.89 → **0.88** | 0.88 → **0.88** | 0.84 → **0.79** | 0.00 → **0.00** | 0.55 | 0.1 / 0.15 |

## toyota test1

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| toyota | joint_itransformer | 1.21 → **1.17** | 1.57 → **1.59** | 57.26 → **54.17** | 0.18 → **0.06** | 0.35 → **0.06** | 25.59 → **2.30** | 0.95 → **0.94** | 0.93 → **0.93** | 0.97 → **0.97** | 0.77 → **0.79** | 0.05 | 0.1 / 0.1 |

## toyota test2

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| toyota | joint_itransformer | 1.55 → **1.57** | 1.55 → **1.55** | 117.46 → **115.30** | 0.16 → **0.04** | 0.26 → **0.04** | 22.94 → **2.87** | 0.87 → **0.85** | 0.93 → **0.92** | 0.89 → **0.88** | 0.84 → **0.87** | 0.02 | 0.1 / 0.1 |

# ADR-0024 adoption rule (joint_itransformer)

| condition | split | result | pass |
|---|---|---|---|
| 1 gap ≤ real step | calce test | 0.151 vs 0.334 (cells ok 4/4) | yes |
| 2 RUL jitter below raw | calce test | 4/4 cells | yes |
| 3 F-A RMSE ≤ +5 % | calce test | 3.13 → 2.84 (-9.2 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | calce test | 3.93 → 3.67 (-6.6 %) | yes |
| 3 RUL MAE ≤ +5 % | calce test | 47.43 → 47.22 (-0.4 %) | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | calce test | 0.924 → 0.920 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | calce test | 0.926 → 0.926 | yes |
| 1 gap ≤ real step | nasa test | 0.431 vs 0.548 (cells ok 2/4) | **no** |
| 2 RUL jitter below raw | nasa test | 4/4 cells | yes |
| 3 F-A RMSE ≤ +5 % | nasa test | 5.53 → 4.59 (-16.9 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | nasa test | 6.67 → 6.82 (+2.2 %) | yes |
| 3 RUL MAE ≤ +5 % | nasa test | 19.08 → 20.08 (+5.2 %) | **no** |
| 4 F-A coverage stays in 0.90 ± 0.05 | nasa test | 0.889 → 0.884 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | nasa test | 0.885 → 0.881 | yes |
| 1 gap ≤ real step | toyota test1 | 0.055 vs 0.053 (cells ok 7/43) | **no** |
| 2 RUL jitter ≤ 2 | toyota test1 | 2.30 (raw 25.59) | **no** |
| 3 F-A RMSE not worse | toyota test1 | Δ -0.042 [-0.092, +0.017] | yes |
| 3 F-B RMSE h50 not worse | toyota test1 | Δ +0.023 [-0.022, +0.067] | yes |
| 3 RUL MAE not worse | toyota test1 | Δ -3.089 [-4.443, -1.680] | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | toyota test1 | 0.948 → 0.939 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | toyota test1 | 0.931 → 0.926 | yes |
| 1 gap ≤ real step | toyota test2 | 0.038 vs 0.021 (cells ok 0/40) | **no** |
| 2 RUL jitter ≤ 2 | toyota test2 | 2.87 (raw 22.94) | **no** |
| 3 F-A RMSE not worse | toyota test2 | Δ +0.024 [+0.010, +0.038] | **no** |
| 3 F-B RMSE h50 not worse | toyota test2 | Δ +0.004 [-0.005, +0.013] | yes |
| 3 RUL MAE not worse | toyota test2 | Δ -2.154 [-3.228, -1.118] | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | toyota test2 | 0.870 → 0.854 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | toyota test2 | 0.932 → 0.917 | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | toyota test2 | 0.890 → 0.880 | yes |

**Verdict: NOT ADOPTED** (all conditions must pass).
