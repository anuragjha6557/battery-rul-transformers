# Toyota field learning curve (ADR-0024 A4)

RMSE % SOH (F-A: soh; F-B: forecast h = 50), runner's pooled overall metric, mean ± sd over seeds 0-2 (training-cell subsets drawn per seed). 41 = all official training cells (`field_final`).


## forecast test1

| model | 10 cells | 20 cells | 41 cells |
|---|---|---|---|
| itransformer | 2.34 ± 0.24 | 1.93 ± 0.29 | 1.29 ± 0.06 |
| lgbm | 1.37 ± 0.07 | 1.36 ± 0.13 | 0.94 ± 0.00 |
| lstm | 2.11 ± 0.22 | 1.88 ± 0.42 | 1.03 ± 0.03 |

## forecast test2

| model | 10 cells | 20 cells | 41 cells |
|---|---|---|---|
| itransformer | 2.46 ± 0.12 | 2.70 ± 0.25 | 2.02 ± 0.04 |
| lgbm | 2.15 ± 0.32 | 2.46 ± 0.05 | 2.42 ± 0.00 |
| lstm | 2.01 ± 0.61 | 1.94 ± 0.27 | 2.28 ± 0.18 |

## soh test1

| model | 10 cells | 20 cells | 41 cells |
|---|---|---|---|
| itransformer | 2.25 ± 0.28 | 1.63 ± 0.06 | 1.10 ± 0.14 |
| lgbm | 1.33 ± 0.09 | 1.30 ± 0.12 | 0.98 ± 0.00 |
| lstm | 1.39 ± 0.06 | 1.38 ± 0.06 | 1.30 ± 0.01 |

## soh test2

| model | 10 cells | 20 cells | 41 cells |
|---|---|---|---|
| itransformer | 2.09 ± 0.12 | 1.87 ± 0.34 | 1.59 ± 0.17 |
| lgbm | 1.75 ± 0.07 | 2.03 ± 0.23 | 2.52 ± 0.00 |
| lstm | 2.12 ± 0.43 | 2.33 ± 0.57 | 2.16 ± 0.04 |
