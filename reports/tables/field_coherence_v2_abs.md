# ADR-0024 Stage B: raw heads vs coherent outputs (field_final, test cells)


## calce test

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| calce | itransformer | 3.24 → **2.95** | 3.99 → **3.34** | 47.58 → **46.82** | 1.75 → **0.14** | 1.04 → **0.37** | 8.11 → **0.98** | 0.91 → **0.91** | 0.90 → **0.91** | 0.65 → **0.63** | 0.01 → **0.02** | 0.33 | 0.2 / 0.1 |
| calce | lgbm | 4.15 → **4.14** | 4.69 → **4.35** | 65.74 → **74.31** | 0.80 → **0.11** | 0.35 → **0.34** | 1.74 → **2.26** | 0.94 → **0.95** | 0.94 → **0.94** | 0.86 → **0.86** | 0.00 → **0.00** | 0.33 | 1 / 1 |
| calce | lstm | 2.09 → **2.11** | 2.77 → **2.77** | 50.46 → **50.42** | 0.96 → **0.10** | 0.32 → **0.32** | 0.84 → **0.60** | 0.87 → **0.87** | 0.89 → **0.89** | 0.64 → **0.64** | 0.09 → **0.10** | 0.33 | 1 / 0.65 |

## nasa test

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| nasa | itransformer | 4.73 → **4.00** | 5.97 → **6.00** | 15.23 → **15.73** | 3.06 → **0.31** | 1.93 → **0.61** | 3.85 → **1.17** | 0.80 → **0.80** | 0.82 → **0.82** | 0.86 → **0.77** | 0.00 → **0.00** | 0.55 | 0.15 / 0.1 |
| nasa | lgbm | 3.94 → **3.93** | 6.47 → **6.50** | 24.25 → **23.76** | 1.03 → **0.21** | 0.69 → **0.64** | 1.58 → **1.09** | 0.88 → **0.88** | 0.83 → **0.82** | 0.87 → **0.94** | 0.00 → **0.00** | 0.55 | 0.75 / 0.5 |
| nasa | lstm | 4.41 → **4.07** | 5.66 → **6.57** | 20.91 → **21.94** | 3.10 → **0.35** | 0.52 → **0.50** | 1.65 → **1.00** | 0.79 → **0.79** | 0.90 → **0.84** | 0.76 → **0.74** | 0.00 → **0.00** | 0.55 | 0.75 / 0.3 |

## toyota test1

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| toyota | itransformer | 1.02 → **0.95** | 1.25 → **1.25** | 55.86 → **55.29** | 0.65 → **0.05** | 0.33 → **0.08** | 14.30 → **1.99** | 0.92 → **0.91** | 0.90 → **0.91** | 0.96 → **0.96** | 0.79 → **0.79** | 0.05 | 0.2 / 0.1 |
| toyota | lgbm | 0.95 → **0.96** | 0.93 → **0.93** | 51.19 → **50.76** | 0.11 → **0.03** | 0.08 → **0.05** | 7.42 → **3.67** | 0.96 → **0.96** | 0.94 → **0.94** | 0.96 → **0.96** | 0.78 → **0.78** | 0.05 | 0.5 / 0.5 |
| toyota | lstm | 1.07 → **1.07** | 0.98 → **1.23** | 53.29 → **53.28** | 0.52 → **0.04** | 0.04 → **0.04** | 1.76 → **1.76** | 0.91 → **0.91** | 0.90 → **0.89** | 0.94 → **0.94** | 0.85 → **0.84** | 0.05 | 0.5 / 1 |

## toyota test2

| data | model | F-A RMSE raw → coh | F-B RMSE h50 raw → coh | RUL MAE raw → coh | gap raw → coh | SOH jitter raw → coh | RUL jitter raw → coh | F-A cov raw → coh | F-B cov raw → coh | RUL cov raw → coh | useful h50 raw → coh | real step | alpha soh / eol |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| toyota | itransformer | 1.54 → **1.52** | 1.89 → **1.90** | 148.08 → **147.82** | 0.91 → **0.03** | 0.24 → **0.06** | 14.71 → **3.10** | 0.78 → **0.76** | 0.69 → **0.68** | 0.73 → **0.72** | 0.87 → **0.87** | 0.02 | 0.2 / 0.1 |
| toyota | lgbm | 2.55 → **2.56** | 2.45 → **2.45** | 153.23 → **153.41** | 0.19 → **0.02** | 0.04 → **0.03** | 3.54 → **2.05** | 0.86 → **0.86** | 0.85 → **0.85** | 0.92 → **0.92** | 0.75 → **0.75** | 0.02 | 0.5 / 0.5 |
| toyota | lstm | 2.16 → **2.17** | 2.28 → **2.56** | 157.34 → **157.34** | 0.72 → **0.03** | 0.02 → **0.02** | 1.29 → **1.29** | 0.70 → **0.71** | 0.66 → **0.52** | 0.72 → **0.72** | 0.99 → **0.99** | 0.02 | 0.5 / 1 |

# ADR-0024 adoption rule (itransformer)

| condition | split | result | pass |
|---|---|---|---|
| 1 gap ≤ real step | calce test | 0.139 vs 0.334 (cells ok 4/4) | yes |
| 2 RUL jitter below raw | calce test | 4/4 cells | yes |
| 3 F-A RMSE ≤ +5 % | calce test | 3.24 → 2.95 (-9.2 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | calce test | 3.99 → 3.34 (-16.2 %) | yes |
| 3 RUL MAE ≤ +5 % | calce test | 47.58 → 46.82 (-1.6 %) | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | calce test | 0.909 → 0.909 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | calce test | 0.904 → 0.909 | yes |
| 1 gap ≤ real step | nasa test | 0.315 vs 0.548 (cells ok 4/4) | yes |
| 2 RUL jitter below raw | nasa test | 4/4 cells | yes |
| 3 F-A RMSE ≤ +5 % | nasa test | 4.73 → 4.00 (-15.5 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | nasa test | 5.97 → 6.00 (+0.5 %) | yes |
| 3 RUL MAE ≤ +5 % | nasa test | 15.23 → 15.73 (+3.3 %) | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | nasa test | 0.858 → 0.767 | **no** |
| 1 gap ≤ real step | toyota test1 | 0.045 vs 0.053 (cells ok 16/43) | yes |
| 2 RUL jitter ≤ 2 | toyota test1 | 1.99 (raw 14.30) | yes |
| 3 F-A RMSE not worse | toyota test1 | Δ -0.065 [-0.095, -0.033] | yes |
| 3 F-B RMSE h50 not worse | toyota test1 | Δ -0.008 [-0.043, +0.027] | yes |
| 3 RUL MAE not worse | toyota test1 | Δ -0.578 [-1.470, +0.155] | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | toyota test1 | 0.916 → 0.913 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | toyota test1 | 0.902 → 0.906 | yes |
| 1 gap ≤ real step | toyota test2 | 0.032 vs 0.021 (cells ok 0/40) | **no** |
| 2 RUL jitter ≤ 2 | toyota test2 | 3.10 (raw 14.71) | **no** |
| 3 F-A RMSE not worse | toyota test2 | Δ -0.013 [-0.025, -0.001] | yes |
| 3 F-B RMSE h50 not worse | toyota test2 | Δ +0.007 [-0.021, +0.034] | yes |
| 3 RUL MAE not worse | toyota test2 | Δ -0.263 [-1.149, +0.642] | yes |

**Verdict: NOT ADOPTED** (all conditions must pass).

# ADR-0024 adoption rule (lgbm)

| condition | split | result | pass |
|---|---|---|---|
| 1 gap ≤ real step | calce test | 0.108 vs 0.334 (cells ok 4/4) | yes |
| 2 RUL jitter below raw | calce test | 1/4 cells | **no** |
| 3 F-A RMSE ≤ +5 % | calce test | 4.15 → 4.14 (-0.2 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | calce test | 4.69 → 4.35 (-7.3 %) | yes |
| 3 RUL MAE ≤ +5 % | calce test | 65.74 → 74.31 (+13.0 %) | **no** |
| 4 F-A coverage stays in 0.90 ± 0.05 | calce test | 0.942 → 0.946 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | calce test | 0.944 → 0.944 | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | calce test | 0.865 → 0.864 | yes |
| 1 gap ≤ real step | nasa test | 0.214 vs 0.548 (cells ok 3/4) | **no** |
| 2 RUL jitter below raw | nasa test | 3/4 cells | **no** |
| 3 F-A RMSE ≤ +5 % | nasa test | 3.94 → 3.93 (-0.3 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | nasa test | 6.47 → 6.50 (+0.4 %) | yes |
| 3 RUL MAE ≤ +5 % | nasa test | 24.25 → 23.76 (-2.0 %) | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | nasa test | 0.880 → 0.880 | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | nasa test | 0.870 → 0.942 | yes |
| 1 gap ≤ real step | toyota test1 | 0.033 vs 0.053 (cells ok 43/43) | yes |
| 2 RUL jitter ≤ 2 | toyota test1 | 3.67 (raw 7.42) | **no** |
| 3 F-A RMSE not worse | toyota test1 | Δ +0.017 [+0.011, +0.023] | **no** |
| 3 F-B RMSE h50 not worse | toyota test1 | Δ -0.000 [-0.000, +0.000] | yes |
| 3 RUL MAE not worse | toyota test1 | Δ -0.423 [-0.689, -0.184] | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | toyota test1 | 0.937 → 0.937 | yes |
| 1 gap ≤ real step | toyota test2 | 0.025 vs 0.021 (cells ok 9/40) | **no** |
| 2 RUL jitter ≤ 2 | toyota test2 | 2.05 (raw 3.54) | **no** |
| 3 F-A RMSE not worse | toyota test2 | Δ +0.005 [+0.005, +0.007] | **no** |
| 3 F-B RMSE h50 not worse | toyota test2 | Δ +0.000 [+0.000, +0.000] | **no** |
| 3 RUL MAE not worse | toyota test2 | Δ +0.185 [+0.107, +0.260] | **no** |
| 4 F-A coverage stays in 0.90 ± 0.05 | toyota test2 | 0.857 → 0.860 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | toyota test2 | 0.854 → 0.854 | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | toyota test2 | 0.922 → 0.922 | yes |

**Verdict: NOT ADOPTED** (all conditions must pass).

# ADR-0024 adoption rule (lstm)

| condition | split | result | pass |
|---|---|---|---|
| 1 gap ≤ real step | calce test | 0.103 vs 0.334 (cells ok 4/4) | yes |
| 2 RUL jitter below raw | calce test | 4/4 cells | yes |
| 3 F-A RMSE ≤ +5 % | calce test | 2.09 → 2.11 (+0.9 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | calce test | 2.77 → 2.77 (-0.2 %) | yes |
| 3 RUL MAE ≤ +5 % | calce test | 50.46 → 50.42 (-0.1 %) | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | calce test | 0.873 → 0.871 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | calce test | 0.889 → 0.890 | yes |
| 1 gap ≤ real step | nasa test | 0.348 vs 0.548 (cells ok 3/4) | **no** |
| 2 RUL jitter below raw | nasa test | 4/4 cells | yes |
| 3 F-A RMSE ≤ +5 % | nasa test | 4.41 → 4.07 (-7.7 %) | yes |
| 3 F-B RMSE h50 ≤ +5 % | nasa test | 5.66 → 6.57 (+16.0 %) | **no** |
| 3 RUL MAE ≤ +5 % | nasa test | 20.91 → 21.94 (+5.0 %) | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | nasa test | 0.897 → 0.845 | **no** |
| 1 gap ≤ real step | toyota test1 | 0.040 vs 0.053 (cells ok 34/43) | yes |
| 2 RUL jitter ≤ 2 | toyota test1 | 1.76 (raw 1.76) | yes |
| 3 F-A RMSE not worse | toyota test1 | Δ +0.000 [-0.007, +0.009] | yes |
| 3 F-B RMSE h50 not worse | toyota test1 | Δ +0.255 [+0.106, +0.451] | **no** |
| 3 RUL MAE not worse | toyota test1 | Δ -0.009 [-0.021, +0.000] | yes |
| 4 F-A coverage stays in 0.90 ± 0.05 | toyota test1 | 0.908 → 0.906 | yes |
| 4 F-B h50 coverage stays in 0.90 ± 0.05 | toyota test1 | 0.903 → 0.888 | yes |
| 4 RUL coverage stays in 0.90 ± 0.05 | toyota test1 | 0.939 → 0.939 | yes |
| 1 gap ≤ real step | toyota test2 | 0.029 vs 0.021 (cells ok 5/40) | **no** |
| 2 RUL jitter ≤ 2 | toyota test2 | 1.29 (raw 1.29) | yes |
| 3 F-A RMSE not worse | toyota test2 | Δ +0.014 [+0.011, +0.016] | **no** |
| 3 F-B RMSE h50 not worse | toyota test2 | Δ +0.279 [+0.209, +0.351] | **no** |
| 3 RUL MAE not worse | toyota test2 | Δ +0.000 [-0.000, +0.000] | yes |

**Verdict: NOT ADOPTED** (all conditions must pass).
