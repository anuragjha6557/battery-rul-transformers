# Field SOH estimation: what LightGBM relies on (ADR-0024 A2)

Share of mean |SHAP| of the median model on held-out cells, summed per input signal.


## nasa test

| signal | share |
|---|---|
| fld_q_v01 | 0.19 |
| fld_ica_v | 0.14 |
| ir_ohm | 0.07 |
| fld_q_v06 | 0.07 |
| fld_ica_h | 0.06 |
| fld_q_v07 | 0.06 |
| fld_q_v11 | 0.04 |
| fld_q_v04 | 0.04 |

## calce test

| signal | share |
|---|---|
| fld_ica_h | 0.20 |
| fld_win_dq_ah | 0.15 |
| ir_ohm | 0.14 |
| fld_q_v14 | 0.09 |
| fld_q_v01 | 0.06 |
| fld_q_v12 | 0.05 |
| fld_q_v11 | 0.04 |
| fld_q_v13 | 0.04 |

## toyota test1

| signal | share |
|---|---|
| fld_relax_v1 | 0.45 |
| log_age | 0.14 |
| cycle_count | 0.10 |
| fld_relax_dv | 0.07 |
| fld_relax_v0 | 0.05 |
| fld_win_dq_ah | 0.05 |
| ir_ohm | 0.04 |
| fld_ica_h | 0.03 |

## toyota test2

| signal | share |
|---|---|
| fld_relax_v1 | 0.39 |
| log_age | 0.12 |
| fld_relax_dv | 0.10 |
| cycle_count | 0.09 |
| ir_ohm | 0.08 |
| fld_win_dq_ah | 0.05 |
| fld_relax_v0 | 0.04 |
| fld_chg_temp_max_c | 0.04 |
