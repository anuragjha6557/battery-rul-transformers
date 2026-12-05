## Life-stage slices: lab setting


### SOH estimation (F-A)

| Data | Model | all RMSE %SOH | all coverage | early RMSE %SOH | early coverage | mid RMSE %SOH | mid coverage | late RMSE %SOH | late coverage |
|---|---|---|---|---|---|---|---|---|---|
| CALCE | iTransformer | 1.26 | 0.91 | 1.29 | 0.91 | 1.20 | 0.92 | 1.26 | 0.92 |
| CALCE | iTransformer-SC | 1.27 | 0.91 | 1.27 | 0.89 | 1.19 | 0.92 | 1.29 | 0.91 |
| CALCE | LightGBM | 1.19 | 0.91 | 1.84 | 0.88 | 0.98 | 0.94 | 1.01 | 0.91 |
| CALCE | LSTM | 1.62 | 0.90 | 1.69 | 0.89 | 1.52 | 0.90 | 1.64 | 0.90 |
| CALCE | PatchTST | 1.96 | 0.91 | 2.03 | 0.90 | 1.84 | 0.91 | 1.98 | 0.91 |
| NASA | iTransformer | 0.70 | 0.88 | 0.51 | 0.77 | 0.63 | 0.92 | 0.75 | 0.89 |
| NASA | iTransformer-SC | 0.70 | 0.90 | 0.50 | 0.79 | 0.62 | 0.92 | 0.75 | 0.91 |
| NASA | LightGBM | 0.93 | 0.92 | 0.64 | 0.96 | 1.03 | 0.88 | 0.94 | 0.91 |
| NASA | LSTM | 1.19 | 0.93 | 1.13 | 0.95 | 1.26 | 0.92 | 1.13 | 0.93 |
| NASA | PatchTST | 0.93 | 0.90 | 0.61 | 0.76 | 1.06 | 0.92 | 0.93 | 0.93 |
| Toyota test1 | iTransformer | 0.20 | 0.90 | 0.10 | 0.92 | 0.30 | 0.88 | 0.08 | 0.89 |
| Toyota test1 | iTransformer-SC | 0.20 | 0.90 | 0.10 | 0.92 | 0.30 | 0.89 | 0.08 | 0.90 |
| Toyota test1 | LightGBM | 0.24 | 0.88 | 0.11 | 0.90 | 0.36 | 0.89 | 0.10 | 0.85 |
| Toyota test1 | LSTM | 0.24 | 0.88 | 0.11 | 0.90 | 0.36 | 0.87 | 0.10 | 0.87 |
| Toyota test1 | PatchTST | 0.20 | 0.90 | 0.10 | 0.93 | 0.29 | 0.88 | 0.08 | 0.91 |
| Toyota test2 | iTransformer | 0.03 | 0.81 | 0.03 | 0.70 | 0.03 | 0.77 | 0.02 | 0.97 |
| Toyota test2 | iTransformer-SC | 0.04 | 0.81 | 0.04 | 0.82 | 0.05 | 0.71 | 0.03 | 0.95 |
| Toyota test2 | LightGBM | 0.03 | 0.98 | 0.02 | 0.98 | 0.02 | 0.98 | 0.03 | 0.97 |
| Toyota test2 | LSTM | 0.03 | 0.97 | 0.02 | 0.97 | 0.02 | 0.97 | 0.03 | 0.97 |
| Toyota test2 | PatchTST | 0.02 | 0.97 | 0.02 | 0.95 | 0.02 | 0.96 | 0.01 | 0.99 |

### Forecast h = 50

| Data | Model | all RMSE %SOH | all coverage | early RMSE %SOH | early coverage | mid RMSE %SOH | mid coverage | late RMSE %SOH | late coverage |
|---|---|---|---|---|---|---|---|---|---|
| CALCE | iTransformer | 3.13 | 0.90 | 2.51 | 0.93 | 2.15 | 0.91 | 3.60 | 0.88 |
| CALCE | iTransformer-SC | 3.09 | 0.89 | 2.59 | 0.93 | 2.08 | 0.90 | 3.55 | 0.87 |
| CALCE | LightGBM | 2.84 | 0.90 | 2.54 | 0.94 | 2.10 | 0.90 | 3.18 | 0.89 |
| CALCE | LSTM | 3.12 | 0.90 | 3.52 | 0.86 | 2.06 | 0.93 | 3.22 | 0.90 |
| CALCE | PatchTST | 3.80 | 0.89 | 2.90 | 0.88 | 2.17 | 0.89 | 4.48 | 0.90 |
| NASA | iTransformer | 5.38 | 0.90 | 8.36 | 0.64 | 5.48 | 0.94 | 2.61 | 1.00 |
| NASA | iTransformer-SC | 4.05 | 0.89 | 5.45 | 0.65 | 4.27 | 0.93 | 2.50 | 1.00 |
| NASA | LightGBM | 3.24 | 0.91 | 3.66 | 0.75 | 4.03 | 0.78 | 2.69 | 0.98 |
| NASA | LSTM | 3.58 | 0.93 | 4.26 | 0.90 | 3.87 | 0.86 | 2.84 | 0.99 |
| NASA | PatchTST | 4.02 | 0.89 | 4.15 | 0.86 | 5.09 | 0.85 | 2.86 | 0.92 |
| Toyota test1 | iTransformer | 0.42 | 0.91 | 0.27 | 0.94 | 0.46 | 0.90 | 0.48 | 0.88 |
| Toyota test1 | iTransformer-SC | 0.55 | 0.90 | 0.35 | 0.88 | 0.58 | 0.89 | 0.68 | 0.94 |
| Toyota test1 | LightGBM | 0.47 | 0.93 | 0.25 | 0.96 | 0.53 | 0.93 | 0.57 | 0.88 |
| Toyota test1 | LSTM | 0.55 | 0.90 | 0.29 | 0.92 | 0.64 | 0.88 | 0.62 | 0.91 |
| Toyota test1 | PatchTST | 0.54 | 0.90 | 0.33 | 0.87 | 0.50 | 0.90 | 0.75 | 0.94 |
| Toyota test2 | iTransformer | 0.20 | 0.95 | 0.09 | 0.98 | 0.08 | 0.98 | 0.36 | 0.88 |
| Toyota test2 | iTransformer-SC | 0.18 | 0.98 | 0.11 | 0.97 | 0.09 | 0.99 | 0.32 | 0.99 |
| Toyota test2 | LightGBM | 0.30 | 0.73 | 0.22 | 0.73 | 0.25 | 0.60 | 0.43 | 0.95 |
| Toyota test2 | LSTM | 0.28 | 0.64 | 0.22 | 0.49 | 0.24 | 0.60 | 0.39 | 0.89 |
| Toyota test2 | PatchTST | 0.19 | 0.96 | 0.10 | 0.94 | 0.09 | 0.96 | 0.33 | 0.99 |

### RUL

| Data | Model | all MAE cycles | all optimistic | early MAE cycles | early optimistic | mid MAE cycles | mid optimistic | late MAE cycles | late optimistic |
|---|---|---|---|---|---|---|---|---|---|
| CALCE | iTransformer | 68 | 0.57 | 68 | 0.44 | 79 | 0.49 | 54 | 0.81 |
| CALCE | iTransformer-SC | 68 | 0.57 | 62 | 0.46 | 83 | 0.50 | 52 | 0.77 |
| CALCE | LightGBM | 75 | 0.44 | 93 | 0.24 | 79 | 0.39 | 51 | 0.70 |
| CALCE | LSTM | 72 | 0.50 | 81 | 0.37 | 81 | 0.39 | 53 | 0.76 |
| CALCE | PatchTST | 111 | 0.51 | 109 | 0.17 | 74 | 0.48 | 162 | 0.88 |
| NASA | iTransformer | 17 | 0.53 | 20 | 0.30 | 16 | 0.45 | 14 | 0.82 |
| NASA | iTransformer-SC | 18 | 0.53 | 25 | 0.30 | 16 | 0.44 | 14 | 0.84 |
| NASA | LightGBM | 20 | 0.54 | 29 | 0.25 | 16 | 0.47 | 18 | 0.89 |
| NASA | LSTM | 17 | 0.57 | 24 | 0.37 | 17 | 0.55 | 13 | 0.76 |
| NASA | PatchTST | 36 | 0.38 | 59 | 0.15 | 33 | 0.31 | 19 | 0.66 |
| Toyota test1 | iTransformer | 125 | 0.41 | 247 | 0.33 | 107 | 0.41 | 30 | 0.49 |
| Toyota test1 | iTransformer-SC | 121 | 0.44 | 264 | 0.31 | 89 | 0.47 | 24 | 0.52 |
| Toyota test1 | LightGBM | 92 | 0.45 | 174 | 0.34 | 86 | 0.44 | 21 | 0.59 |
| Toyota test1 | LSTM | 101 | 0.43 | 177 | 0.34 | 100 | 0.43 | 27 | 0.51 |
| Toyota test1 | PatchTST | 327 | 0.27 | 553 | 0.13 | 284 | 0.27 | 165 | 0.42 |
| Toyota test2 | iTransformer | 147 | 0.53 | 298 | 0.24 | 108 | 0.48 | 52 | 0.88 |
| Toyota test2 | iTransformer-SC | 135 | 0.54 | 278 | 0.16 | 101 | 0.63 | 38 | 0.79 |
| Toyota test2 | LightGBM | 219 | 0.23 | 447 | 0.00 | 191 | 0.08 | 33 | 0.65 |
| Toyota test2 | LSTM | 198 | 0.31 | 392 | 0.03 | 172 | 0.21 | 41 | 0.74 |
| Toyota test2 | PatchTST | 483 | 0.02 | 809 | 0.00 | 488 | 0.00 | 155 | 0.05 |

Life stage = origin cycle / EOL cycle (early < 0.3 ≤ mid < 0.7 ≤ late), evaluation only. Coverage: 90 % CQR intervals calibrated on inner-validation cells. Optimistic = share of RUL predictions above the true RUL. Metrics pool all windows of a split (the runner's logged `overall` metric), then average over seeds; the headline tables average per-cell errors instead, so Toyota `all` values differ slightly from them. Generated by `scripts/slice_metrics.py`.
