# ADR-0027: joint model (raw) vs option 2 (iTransformer-rel + V2)

|                        | ('calce', 'test')        | ('nasa', 'test')         | ('toyota', 'test1')      | ('toyota', 'test2')         |
|:-----------------------|:-------------------------|:-------------------------|:-------------------------|:----------------------------|
| n                      | 12                       | 12                       | 129                      | 120                         |
| rmse_a live/opt2/joint | 3.244 / 2.846 / 3.758    | 4.733 / 3.421 / 6.724    | 1.020 / 1.045 / 1.511    | 1.538 / 1.690 / 1.390       |
| rmse_f live/opt2/joint | 3.985 / 3.224 / 4.917    | 5.975 / 6.050 / 8.991    | 1.255 / 1.304 / 1.793    | 1.888 / 1.361 / 1.783       |
| mae_r live/opt2/joint  | 47.585 / 48.454 / 50.517 | 15.226 / 18.017 / 20.028 | 55.863 / 59.965 / 62.330 | 148.084 / 115.689 / 123.054 |
| gap live/opt2/joint    | 1.751 / 0.136 / 1.721    | 3.057 / 0.326 / 3.544    | 0.645 / 0.048 / 0.484    | 0.912 / 0.035 / 0.461       |
| jit_r live/opt2/joint  | 8.112 / 1.005 / 12.525   | 3.852 / 1.088 / 3.805    | 14.305 / 2.332 / 30.001  | 14.713 / 3.061 / 30.123     |
| cov_a live/opt2/joint  | 0.909 / 0.937 / 0.926    | 0.796 / 0.830 / 0.914    | 0.916 / 0.911 / 0.960    | 0.783 / 0.799 / 0.951       |
| cov_f live/opt2/joint  | 0.904 / 0.920 / 0.929    | 0.823 / 0.814 / 0.873    | 0.902 / 0.908 / 0.931    | 0.685 / 0.835 / 0.900       |
| cov_r live/opt2/joint  | 0.652 / 0.705 / 0.774    | 0.858 / 0.740 / 0.853    | 0.965 / 0.961 / 0.977    | 0.731 / 0.887 / 0.891       |

## Adoption rule

| condition | split | result | pass |
|---|---|---|---|
| 1 F-A RMSE ≤ +5 % | calce test | 2.846 → 3.758 (+32.0 %) | **no** |
| 1 F-B h50 RMSE ≤ +5 % | calce test | 3.224 → 4.917 (+52.5 %) | **no** |
| 1 RUL MAE ≤ +5 % | calce test | 48.454 → 50.517 (+4.3 %) | yes |
| 2 gap ≤ option 2 | calce test | 0.136 → 1.721 | **no** |
| 3 RUL jitter ≤ 1.2 x option 2 | calce test | 1.01 → 12.52 | **no** |
| 4 F-A coverage in 0.90 ± 0.05 | calce test | 0.937 → 0.926 | yes |
| 4 F-B h50 coverage in 0.90 ± 0.05 | calce test | 0.920 → 0.929 | yes |
| 1 F-A RMSE ≤ +5 % | nasa test | 3.421 → 6.724 (+96.6 %) | **no** |
| 1 F-B h50 RMSE ≤ +5 % | nasa test | 6.050 → 8.991 (+48.6 %) | **no** |
| 1 RUL MAE ≤ +5 % | nasa test | 18.017 → 20.028 (+11.2 %) | **no** |
| 2 gap ≤ option 2 | nasa test | 0.326 → 3.544 | **no** |
| 3 RUL jitter ≤ 1.2 x option 2 | nasa test | 1.09 → 3.80 | **no** |
| 1 F-A RMSE not worse | toyota test1 | 1.045 → 1.511, Δ CI [+0.289, +0.625] | **no** |
| 1 F-B h50 RMSE not worse | toyota test1 | 1.304 → 1.793, Δ CI [+0.336, +0.627] | **no** |
| 1 RUL MAE not worse | toyota test1 | 59.965 → 62.330, Δ CI [-1.747, +5.945] | yes |
| 2 gap ≤ option 2 | toyota test1 | 0.048 → 0.484 | **no** |
| 3 RUL jitter ≤ 1.2 x option 2 | toyota test1 | 2.33 → 30.00 | **no** |
| 4 F-A coverage in 0.90 ± 0.05 | toyota test1 | 0.911 → 0.960 | **no** |
| 4 F-B h50 coverage in 0.90 ± 0.05 | toyota test1 | 0.908 → 0.931 | yes |
| 1 F-A RMSE not worse | toyota test2 | 1.690 → 1.390, Δ CI [-0.352, -0.241] | yes |
| 1 F-B h50 RMSE not worse | toyota test2 | 1.361 → 1.783, Δ CI [+0.368, +0.479] | **no** |
| 1 RUL MAE not worse | toyota test2 | 115.689 → 123.054, Δ CI [+2.023, +12.538] | **no** |
| 2 gap ≤ option 2 | toyota test2 | 0.035 → 0.461 | **no** |
| 3 RUL jitter ≤ 1.2 x option 2 | toyota test2 | 3.06 → 30.12 | **no** |
| 4 RUL coverage in 0.90 ± 0.05 | toyota test2 | 0.887 → 0.891 | yes |

**Verdict: NOT ADOPTED** (all conditions must pass).
