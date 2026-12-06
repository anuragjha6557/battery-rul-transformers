# Best field version (ADR-0025 rule)

| model | features | output | eligible | v2_passes_rule | mean_rank |
|---|---|---|---|---|---|
| lgbm | rel | raw | True | False | 2.83 |
| lstm | rel | raw | True | False | 3.33 |
| itransformer | rel | raw | True | False | 3.33 |
| lstm | abs | raw | True | False | 3.50 |
| itransformer | abs | raw | True | False | 3.67 |
| lgbm | abs | raw | True | False | 4.33 |
| lgbm | abs | V2 | False | False | nan |
| lgbm | rel | V2 | False | False | nan |
| lstm | abs | V2 | False | False | nan |
| lstm | rel | V2 | False | False | nan |
| itransformer | abs | V2 | False | False | nan |
| itransformer | rel | V2 | False | False | nan |

**Winner: lgbm, rel features, raw outputs** (mean rank 2.83).


## Winner vs deployed (iTransformer, abs, raw)

| condition | deployed | winner | difference (winner - deployed) |
|---|---|---|---|
| F-A RMSE · nasa test | 4.73 | 4.24 | -0.497 (better in 3/4 cells) |
| F-B h50 RMSE · nasa test | 5.97 | 4.73 | -1.241 (better in 3/4 cells) |
| RUL MAE · nasa test | 15.23 | 15.40 | +0.176 (better in 2/4 cells) |
| F-A RMSE · calce test | 3.24 | 3.05 | -0.190 (better in 2/4 cells) |
| F-B h50 RMSE · calce test | 3.99 | 3.60 | -0.387 (better in 3/4 cells) |
| RUL MAE · calce test | 47.58 | 55.12 | +7.538 (better in 0/4 cells) |
| F-A RMSE · toyota test1 | 1.02 | 0.73 | -0.287 [-0.360, -0.221] |
| F-B h50 RMSE · toyota test1 | 1.25 | 0.95 | -0.301 [-0.429, -0.160] |
| RUL MAE · toyota test1 | 55.86 | 51.88 | -3.983 [-11.424, +4.937] |
| F-A RMSE · toyota test2 | 1.54 | 2.17 | +0.634 [+0.539, +0.727] |
| F-B h50 RMSE · toyota test2 | 1.89 | 2.14 | +0.249 [+0.015, +0.503] |
| RUL MAE · toyota test2 | 148.08 | 138.52 | -9.562 [-28.394, +7.831] |
