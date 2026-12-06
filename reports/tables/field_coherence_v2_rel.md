# ADR-0024 Stage B: raw heads vs coherent outputs (field_final, test cells)


## calce test

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| calce | itransformer | 3.12 → **2.85** | 3.82 → **3.22** | 49.03 → **48.45** | 1.74 → **0.14** | 0.98 → **0.35** | 8.89 → **1.01** | 0.92 → **0.94** | 0.91 → **0.92** | 0.73 → **0.70** | 0.01 → **0.02** | 0.33 | 0.1 / 0.1 |
| calce | lgbm | 3.05 → **3.05** | 3.60 → **3.63** | 55.12 → **54.75** | 0.87 → **0.10** | 0.36 → **0.33** | 1.82 → **1.93** | 0.94 → **0.94** | 0.95 → **0.95** | 0.89 → **0.89** | 0.00 → **0.00** | 0.33 | 0.75 / 1 |
| calce | lstm | 2.35 → **2.35** | 2.86 → **2.85** | 44.50 → **44.59** | 1.30 → **0.11** | 0.32 → **0.32** | 0.95 → **0.49** | 0.87 → **0.87** | 0.89 → **0.89** | 0.62 → **0.61** | 0.07 → **0.08** | 0.33 | 1 / 0.15 |

## nasa test

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nasa | itransformer | 3.87 → **3.42** | 5.97 → **6.05** | 18.08 → **18.02** | 3.07 → **0.33** | 1.70 → **0.65** | 4.05 → **1.09** | 0.84 → **0.83** | 0.82 → **0.81** | 0.84 → **0.74** | 0.00 → **0.00** | 0.55 | 0.3 / 0.1 |
| nasa | lgbm | 4.24 → **4.24** | 4.73 → **4.74** | 15.40 → **15.08** | 1.41 → **0.20** | 0.58 → **0.58** | 1.17 → **1.06** | 0.88 → **0.88** | 0.82 → **0.82** | 0.91 → **0.92** | 0.00 → **0.00** | 0.55 | 1 / 1 |
| nasa | lstm | 4.18 → **4.02** | 5.72 → **6.71** | 22.41 → **22.92** | 2.69 → **0.47** | 0.50 → **0.49** | 1.59 → **1.33** | 0.83 → **0.83** | 0.90 → **0.86** | 0.66 → **0.63** | 0.00 → **0.00** | 0.55 | 1 / 0.5 |

## toyota test1

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| toyota | itransformer | 1.10 → **1.04** | 1.28 → **1.30** | 63.06 → **59.97** | 0.66 → **0.05** | 0.38 → **0.07** | 21.99 → **2.33** | 0.92 → **0.91** | 0.91 → **0.91** | 0.96 → **0.96** | 0.80 → **0.80** | 0.05 | 0.2 / 0.1 |
| toyota | lgbm | 0.73 → **0.73** | 0.95 → **0.95** | 51.88 → **51.30** | 0.13 → **0.04** | 0.11 → **0.06** | 10.44 → **4.98** | 0.95 → **0.95** | 0.92 → **0.92** | 0.97 → **0.97** | 0.81 → **0.81** | 0.05 | 0.5 / 0.5 |
| toyota | lstm | 1.24 → **1.24** | 1.11 → **1.16** | 52.52 → **52.50** | 0.69 → **0.04** | 0.05 → **0.05** | 2.35 → **2.35** | 0.90 → **0.90** | 0.89 → **0.89** | 0.95 → **0.95** | 0.87 → **0.87** | 0.05 | 1 / 1 |

## toyota test2

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| toyota | itransformer | 1.69 → **1.69** | 1.31 → **1.36** | 118.56 → **115.69** | 0.91 → **0.04** | 0.25 → **0.05** | 19.95 → **3.06** | 0.82 → **0.80** | 0.84 → **0.83** | 0.89 → **0.89** | 0.92 → **0.92** | 0.02 | 0.2 / 0.1 |
| toyota | lgbm | 2.17 → **2.19** | 2.14 → **2.14** | 138.52 → **138.58** | 0.15 → **0.02** | 0.04 → **0.03** | 5.67 → **3.17** | 0.82 → **0.82** | 0.80 → **0.80** | 0.89 → **0.89** | 0.93 → **0.93** | 0.02 | 0.5 / 0.5 |
| toyota | lstm | 2.07 → **2.07** | 3.11 → **3.07** | 128.31 → **128.31** | 0.55 → **0.02** | 0.02 → **0.02** | 1.91 → **1.91** | 0.85 → **0.85** | 0.73 → **0.75** | 0.74 → **0.74** | 1.00 → **1.00** | 0.02 | 1 / 1 |

# ADR-0024 adoption rule (itransformer)

| condition | split | result | pass |
|---|---|---|---|
| 1 gap ≤ real step | calce test | 0.136 vs 0.334 (cells ok 4/4) | yes |
| 2 RUL jitter below raw | calce test | 4/4 cells | yes |
| 3 F-A RMSE ≤ +5 % | calce test | 3.12 → 2.85 (-8.7 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | calce test | 3.82 → 3.22 (-15.7 %) | yes |
| 3 RUL MAE ≤ +5 % | calce test | 49.03 → 48.45 (-1.2 %) | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | calce test | 0.923 → 0.937 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | calce test | 0.911 → 0.920 | yes |
| 1 gap ≤ real step | nasa test | 0.326 vs 0.548 (cells ok 3/4) | **no** |
| 2 RUL jitter below raw | nasa test | 4/4 cells | yes |
| 3 F-A RMSE ≤ +5 % | nasa test | 3.87 → 3.42 (-11.7 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | nasa test | 5.97 → 6.05 (+1.3 %) | yes |
| 3 RUL MAE ≤ +5 % | nasa test | 18.08 → 18.02 (-0.4 %) | yes |
| 1 gap ≤ real step | toyota test1 | 0.048 vs 0.053 (cells ok 12/43) | yes |
| 2 RUL jitter ≤ 2 | toyota test1 | 2.33 (raw 21.99) | **no** |
| 3 F-A RMSE not worse | toyota test1 | Δ -0.059 [-0.096, -0.018] | yes |
| 3 F-B RMSE h50 not worse | toyota test1 | Δ +0.024 [-0.001, +0.048] | yes |
| 3 RUL MAE not worse | toyota test1 | Δ -3.092 [-4.356, -1.821] | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | toyota test1 | 0.915 → 0.911 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | toyota test1 | 0.907 → 0.908 | yes |
| 1 gap ≤ real step | toyota test2 | 0.035 vs 0.021 (cells ok 0/40) | **no** |
| 2 RUL jitter ≤ 2 | toyota test2 | 3.06 (raw 19.95) | **no** |
| 3 F-A RMSE not worse | toyota test2 | Δ +0.005 [-0.014, +0.019] | yes |
| 3 F-B RMSE h50 not worse | toyota test2 | Δ +0.053 [+0.037, +0.071] | **no** |
| 3 RUL MAE not worse | toyota test2 | Δ -2.872 [-4.343, -1.523] | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | toyota test2 | 0.895 → 0.887 | yes |

**Verdict: NOT ADOPTED** (all conditions must pass).

# ADR-0024 adoption rule (lgbm)

| condition | split | result | pass |
|---|---|---|---|
| 1 gap ≤ real step | calce test | 0.104 vs 0.334 (cells ok 4/4) | yes |
| 2 RUL jitter below raw | calce test | 2/4 cells | **no** |
| 3 F-A RMSE ≤ +5 % | calce test | 3.05 → 3.05 (-0.1 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | calce test | 3.60 → 3.63 (+0.8 %) | yes |
| 3 RUL MAE ≤ +5 % | calce test | 55.12 → 54.75 (-0.7 %) | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | calce test | 0.937 → 0.939 | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | calce test | 0.892 → 0.892 | yes |
| 1 gap ≤ real step | nasa test | 0.200 vs 0.548 (cells ok 4/4) | yes |
| 2 RUL jitter below raw | nasa test | 1/4 cells | **no** |
| 3 F-A RMSE ≤ +5 % | nasa test | 4.24 → 4.24 (+0.0 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | nasa test | 4.73 → 4.74 (+0.1 %) | yes |
| 3 RUL MAE ≤ +5 % | nasa test | 15.40 → 15.08 (-2.1 %) | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | nasa test | 0.881 → 0.881 | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | nasa test | 0.908 → 0.922 | yes |
| 1 gap ≤ real step | toyota test1 | 0.042 vs 0.053 (cells ok 26/43) | yes |
| 2 RUL jitter ≤ 2 | toyota test1 | 4.98 (raw 10.44) | **no** |
| 3 F-A RMSE not worse | toyota test1 | Δ +0.003 [-0.006, +0.012] | yes |
| 3 F-B RMSE h50 not worse | toyota test1 | Δ -0.000 [-0.000, +0.000] | yes |
| 3 RUL MAE not worse | toyota test1 | Δ -0.579 [-0.923, -0.271] | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | toyota test1 | 0.917 → 0.917 | yes |
| 1 gap ≤ real step | toyota test2 | 0.023 vs 0.021 (cells ok 11/40) | **no** |
| 2 RUL jitter ≤ 2 | toyota test2 | 3.17 (raw 5.67) | **no** |
| 3 F-A RMSE not worse | toyota test2 | Δ +0.017 [+0.015, +0.018] | **no** |
| 3 F-B RMSE h50 not worse | toyota test2 | Δ -0.001 [-0.001, -0.000] | yes |
| 3 RUL MAE not worse | toyota test2 | Δ +0.062 [-0.028, +0.151] | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | toyota test2 | 0.892 → 0.893 | yes |

**Verdict: NOT ADOPTED** (all conditions must pass).

# ADR-0024 adoption rule (lstm)

| condition | split | result | pass |
|---|---|---|---|
| 1 gap ≤ real step | calce test | 0.109 vs 0.334 (cells ok 4/4) | yes |
| 2 RUL jitter below raw | calce test | 4/4 cells | yes |
| 3 F-A RMSE ≤ +5 % | calce test | 2.35 → 2.35 (+0.0 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | calce test | 2.86 → 2.85 (-0.5 %) | yes |
| 3 RUL MAE ≤ +5 % | calce test | 44.50 → 44.59 (+0.2 %) | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | calce test | 0.867 → 0.867 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | calce test | 0.891 → 0.887 | yes |
| 1 gap ≤ real step | nasa test | 0.472 vs 0.548 (cells ok 3/4) | **no** |
| 2 RUL jitter below raw | nasa test | 3/4 cells | **no** |
| 3 F-A RMSE ≤ +5 % | nasa test | 4.18 → 4.02 (-3.6 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | nasa test | 5.72 → 6.71 (+17.2 %) | **no** |
| 3 RUL MAE ≤ +5 % | nasa test | 22.41 → 22.92 (+2.3 %) | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | nasa test | 0.896 → 0.863 | yes |
| 1 gap ≤ real step | toyota test1 | 0.041 vs 0.053 (cells ok 32/43) | yes |
| 2 RUL jitter ≤ 2 | toyota test1 | 2.35 (raw 2.35) | **no** |
| 3 F-A RMSE not worse | toyota test1 | Δ +0.000 [+0.000, +0.000] | yes |
| 3 F-B RMSE h50 not worse | toyota test1 | Δ +0.050 [+0.001, +0.107] | **no** |
| 3 RUL MAE not worse | toyota test1 | Δ -0.019 [-0.042, -0.003] | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | toyota test1 | 0.896 → 0.896 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | toyota test1 | 0.891 → 0.892 | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | toyota test1 | 0.947 → 0.947 | yes |
| 1 gap ≤ real step | toyota test2 | 0.024 vs 0.021 (cells ok 8/40) | **no** |
| 2 RUL jitter ≤ 2 | toyota test2 | 1.91 (raw 1.91) | yes |
| 3 F-A RMSE not worse | toyota test2 | Δ +0.000 [+0.000, +0.000] | yes |
| 3 F-B RMSE h50 not worse | toyota test2 | Δ -0.035 [-0.042, -0.028] | yes |
| 3 RUL MAE not worse | toyota test2 | Δ -0.000 [-0.000, -0.000] | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | toyota test2 | 0.851 → 0.851 | yes |

**Verdict: NOT ADOPTED** (all conditions must pass).
