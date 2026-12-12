# ADR-0028: tuned joint (raw) vs re-tuned option 2 (per-task + V2)

Columns: live / option 2 (lab-tuned) / option 2 / joint.

|        | ('calce', 'test')                 | ('nasa', 'test')                  | ('toyota', 'test1')               | ('toyota', 'test2')                   |
|:-------|:----------------------------------|:----------------------------------|:----------------------------------|:--------------------------------------|
| n      | 12                                | 12                                | 129                               | 120                                   |
| rmse_a | 3.244 / 2.846 / 2.906 / 3.128     | 4.733 / 3.421 / 3.196 / 5.526     | 1.020 / 1.045 / 0.872 / 1.212     | 1.538 / 1.690 / 1.300 / 1.550         |
| rmse_f | 3.985 / 3.224 / 2.996 / 3.931     | 5.975 / 6.050 / 5.091 / 6.671     | 1.255 / 1.304 / 1.075 / 1.567     | 1.888 / 1.361 / 1.101 / 1.551         |
| mae_r  | 47.585 / 48.454 / 46.917 / 47.430 | 15.226 / 18.017 / 20.149 / 19.084 | 55.863 / 59.965 / 50.717 / 57.258 | 148.084 / 115.689 / 111.505 / 117.457 |
| gap    | 1.751 / 0.136 / 0.125 / 0.737     | 3.057 / 0.326 / 0.258 / 2.220     | 0.645 / 0.048 / 0.035 / 0.181     | 0.912 / 0.035 / 0.019 / 0.160         |
| jit_r  | 8.112 / 1.005 / 0.828 / 8.565     | 3.852 / 1.088 / 0.950 / 3.310     | 14.305 / 2.332 / 2.338 / 25.586   | 14.713 / 3.061 / 3.467 / 22.938       |
| cov_a  | 0.909 / 0.937 / 0.930 / 0.924     | 0.796 / 0.830 / 0.837 / 0.889     | 0.916 / 0.911 / 0.919 / 0.948     | 0.783 / 0.799 / 0.860 / 0.870         |
| cov_f  | 0.904 / 0.920 / 0.919 / 0.926     | 0.823 / 0.814 / 0.805 / 0.885     | 0.902 / 0.908 / 0.896 / 0.931     | 0.685 / 0.835 / 0.835 / 0.932         |
| cov_r  | 0.652 / 0.705 / 0.646 / 0.636     | 0.858 / 0.740 / 0.898 / 0.844     | 0.965 / 0.961 / 0.977 / 0.973     | 0.731 / 0.887 / 0.887 / 0.890         |

## Adoption rule

| condition | split | result | pass |
|---|---|---|---|
| 1 F-A RMSE ≤ +5 % | calce test | 2.906 → 3.128 (+7.6 %) | **no** |
| 1 F-B h50 RMSE ≤ +5 % | calce test | 2.996 → 3.931 (+31.2 %) | **no** |
| 1 RUL MAE ≤ +5 % | calce test | 46.917 → 47.430 (+1.1 %) | yes |
| 2 gap ≤ option 2 | calce test | 0.125 → 0.737 | **no** |
| 3 RUL jitter ≤ 1.2 x option 2 | calce test | 0.83 → 8.56 | **no** |
| 4 F-A coverage in 0.90 ± 0.05 | calce test | 0.930 → 0.924 | yes |
| 4 F-B h50 coverage in 0.90 ± 0.05 | calce test | 0.919 → 0.926 | yes |
| 1 F-A RMSE ≤ +5 % | nasa test | 3.196 → 5.526 (+72.9 %) | **no** |
| 1 F-B h50 RMSE ≤ +5 % | nasa test | 5.091 → 6.671 (+31.0 %) | **no** |
| 1 RUL MAE ≤ +5 % | nasa test | 20.149 → 19.084 (-5.3 %) | yes |
| 2 gap ≤ option 2 | nasa test | 0.258 → 2.220 | **no** |
| 3 RUL jitter ≤ 1.2 x option 2 | nasa test | 0.95 → 3.31 | **no** |
| 4 RUL coverage in 0.90 ± 0.05 | nasa test | 0.898 → 0.844 | **no** |
| 1 F-A RMSE not worse | toyota test1 | 0.872 → 1.212, Δ CI [+0.183, +0.505] | **no** |
| 1 F-B h50 RMSE not worse | toyota test1 | 1.075 → 1.567, Δ CI [+0.380, +0.604] | **no** |
| 1 RUL MAE not worse | toyota test1 | 50.717 → 57.258, Δ CI [+3.670, +10.147] | **no** |
| 2 gap ≤ option 2 | toyota test1 | 0.035 → 0.181 | **no** |
| 3 RUL jitter ≤ 1.2 x option 2 | toyota test1 | 2.34 → 25.59 | **no** |
| 4 F-A coverage in 0.90 ± 0.05 | toyota test1 | 0.919 → 0.948 | yes |
| 4 F-B h50 coverage in 0.90 ± 0.05 | toyota test1 | 0.896 → 0.931 | yes |
| 1 F-A RMSE not worse | toyota test2 | 1.300 → 1.550, Δ CI [+0.209, +0.290] | **no** |
| 1 F-B h50 RMSE not worse | toyota test2 | 1.101 → 1.551, Δ CI [+0.404, +0.495] | **no** |
| 1 RUL MAE not worse | toyota test2 | 111.505 → 117.457, Δ CI [+4.014, +7.985] | **no** |
| 2 gap ≤ option 2 | toyota test2 | 0.019 → 0.160 | **no** |
| 3 RUL jitter ≤ 1.2 x option 2 | toyota test2 | 3.47 → 22.94 | **no** |
| 4 F-A coverage in 0.90 ± 0.05 | toyota test2 | 0.860 → 0.870 | yes |
| 4 RUL coverage in 0.90 ± 0.05 | toyota test2 | 0.887 → 0.890 | yes |

**Verdict: NOT ADOPTED** (all conditions must pass).
