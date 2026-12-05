# Field signal audit (ADR-0024 A1)

Noise-to-trend: residual std around an 11-cycle rolling median / range of that median (lower = cleaner). rho: per-cell Spearman with measured SOH. Drift: standardised mean difference of per-cell medians vs train (Toyota).


## nasa

| signal | noise_to_trend | rho_median | rho_iqr | rho_sign_agree |
|---|---|---|---|---|
| fld_q_v13 | 0.03 | 0.99 | 0.01 | 1.00 |
| fld_q_v12 | 0.03 | 0.99 | 0.01 | 1.00 |
| fld_q_v14 | 0.03 | 0.99 | 0.01 | 1.00 |
| fld_q_v11 | 0.03 | 0.99 | 0.01 | 1.00 |
| fld_win_dt_s | 0.03 | 0.99 | 0.01 | 1.00 |
| fld_win_dq_ah | 0.03 | 0.99 | 0.01 | 1.00 |
| fld_q_v15 | 0.03 | 0.99 | 0.01 | 1.00 |
| fld_q_v10 | 0.03 | 0.99 | 0.01 | 1.00 |
| fld_q_v09 | 0.03 | 0.99 | 0.01 | 1.00 |
| fld_q_v08 | 0.03 | 0.98 | 0.02 | 1.00 |
| fld_q_v07 | 0.03 | 0.98 | 0.02 | 1.00 |
| fld_ica_h | 0.03 | 0.98 | 0.01 | 1.00 |
| fld_q_v06 | 0.03 | 0.98 | 0.02 | 1.00 |
| fld_q_v05 | 0.04 | 0.98 | 0.03 | 1.00 |
| fld_q_v04 | 0.04 | 0.98 | 0.02 | 1.00 |
| fld_q_v03 | 0.04 | 0.98 | 0.02 | 1.00 |
| fld_q_v02 | 0.05 | 0.98 | 0.03 | 1.00 |
| fld_q_v01 | 0.05 | 0.97 | 0.04 | 1.00 |
| ir_ohm | 0.06 | -0.88 | 0.21 | 1.00 |
| fld_ica_v | 0.08 | -0.93 | 0.05 | 1.00 |
| fld_r_dc | 0.10 | -0.32 | 0.49 | 1.00 |
| fld_relax_v1 | 0.14 | -0.93 | 0.10 | 1.00 |
| fld_relax_v0 | 0.14 | -0.93 | 0.10 | 1.00 |
| fld_chg_temp_mean_c | 0.18 | 0.07 | 0.11 | 1.00 |
| charge_temp_max_c | 0.22 | -0.01 | 0.18 | 0.50 |
| fld_chg_temp_max_c | 0.22 | -0.01 | 0.18 | 0.50 |
| charge_temp_mean_c | 0.22 | 0.03 | 0.13 | 0.50 |
| cv_time_s | 0.25 | -0.88 | 0.06 | 1.00 |
| rest_before_s | 43.74 | -0.53 | 0.03 | 1.00 |

## calce

| signal | noise_to_trend | rho_median | rho_iqr | rho_sign_agree |
|---|---|---|---|---|
| fld_q_v13 | 0.01 | 0.98 | 0.00 | 1.00 |
| fld_q_v14 | 0.01 | 0.98 | 0.00 | 1.00 |
| fld_win_dt_s | 0.01 | 0.98 | 0.00 | 1.00 |
| fld_q_v15 | 0.01 | 0.98 | 0.00 | 1.00 |
| fld_win_dq_ah | 0.01 | 0.98 | 0.00 | 1.00 |
| fld_q_v12 | 0.01 | 0.98 | 0.00 | 1.00 |
| fld_q_v11 | 0.01 | 0.98 | 0.00 | 1.00 |
| fld_ica_h | 0.01 | 0.97 | 0.00 | 1.00 |
| fld_q_v10 | 0.01 | 0.98 | 0.00 | 1.00 |
| fld_q_v09 | 0.01 | 0.98 | 0.00 | 1.00 |
| fld_q_v08 | 0.01 | 0.98 | 0.01 | 1.00 |
| fld_q_v07 | 0.01 | 0.98 | 0.01 | 1.00 |
| fld_q_v06 | 0.02 | 0.98 | 0.01 | 1.00 |
| fld_q_v05 | 0.02 | 0.97 | 0.02 | 1.00 |
| fld_q_v04 | 0.02 | 0.97 | 0.03 | 1.00 |
| ir_ohm | 0.03 | -0.95 | 0.15 | 1.00 |
| fld_q_v01 | 0.03 | 0.94 | 0.04 | 1.00 |
| fld_ica_v | 0.03 | -0.93 | 0.05 | 1.00 |
| fld_q_v03 | 0.03 | 0.96 | 0.05 | 1.00 |
| fld_q_v02 | 0.04 | 0.94 | 0.05 | 1.00 |
| fld_relax_v0 | 0.06 | 0.95 | 0.11 | 1.00 |
| fld_relax_v1 | 0.07 | 0.94 | 0.09 | 1.00 |
| fld_relax_dv | 0.11 | 0.86 | 0.09 | 1.00 |
| cv_time_s | 0.31 | -0.76 | 0.06 | 1.00 |
| rest_before_s | 0.73 | 0.03 | 0.07 | 0.75 |

## toyota

| signal | noise_to_trend | rho_median | rho_iqr | rho_sign_agree | drift_test1_smd | drift_test2_smd |
|---|---|---|---|---|---|---|
| fld_relax_v1 | 0.00 | -1.00 | 0.01 | 1.00 | 0.08 | 0.45 |
| fld_relax_v0 | 0.00 | -1.00 | 0.00 | 0.99 | 0.05 | 1.40 |
| fld_relax_dv | 0.01 | 0.12 | 1.02 | 0.56 | 0.03 | -2.94 |
| fld_win_dq_ah | 0.01 | -0.69 | 0.67 | 0.94 | -0.11 | -1.40 |
| fld_win_dt_s | 0.01 | -0.69 | 0.67 | 0.94 | -0.11 | -1.40 |
| ir_ohm | 0.01 | -0.83 | 0.24 | 0.98 | 0.09 | -2.66 |
| fld_ica_h | 0.02 | -0.49 | 0.85 | 0.86 | -0.09 | -1.19 |
| fld_ica_v | 0.03 | -0.31 | 0.22 | 1.00 | -1.40 | nan |
| fld_chg_temp_max_c | 0.05 | -0.17 | 0.54 | 0.64 | 0.02 | 2.05 |
| cv_time_s | 0.05 | -0.47 | 0.54 | 0.84 | -0.06 | -1.77 |
| fld_chg_temp_mean_c | 0.05 | -0.36 | 0.66 | 0.68 | -0.01 | 2.67 |
