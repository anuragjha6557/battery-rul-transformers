# Field error decomposition (ADR-0024 A3)

Units: % SOH (soh, forecast h50), cycles (rul). fast_share = share of the MSE explained by prediction movement around its own 11-origin rolling mean (variance that smoothing can remove).

| task | dataset | split | model | rmse | bias | fast_std | fast_share |
|---|---|---|---|---|---|---|---|
| forecast | calce | test | elasticnet | 2.768 | 0.131 | 0.567 | 0.048 |
| forecast | calce | test | itransformer | 3.961 | 0.335 | 1.448 | 0.143 |
| forecast | calce | test | lgbm | 4.686 | 0.247 | 0.276 | 0.005 |
| forecast | calce | test | lstm | 2.828 | 0.134 | 0.290 | 0.012 |
| forecast | calce | test | patchtst | 8.267 | 0.486 | 4.220 | 0.266 |
| forecast | calce | test | transformer | 3.223 | -0.132 | 0.121 | 0.002 |
| forecast | nasa | test | elasticnet | 7.743 | 4.826 | 0.270 | 0.003 |
| forecast | nasa | test | itransformer | 5.825 | -0.059 | 2.335 | 0.225 |
| forecast | nasa | test | lgbm | 6.471 | 0.250 | 0.329 | 0.011 |
| forecast | nasa | test | lstm | 5.621 | 0.728 | 0.793 | 0.041 |
| forecast | nasa | test | patchtst | 6.157 | 0.190 | 1.845 | 0.119 |
| forecast | nasa | test | transformer | 8.469 | 1.489 | 0.373 | 0.004 |
| forecast | toyota | test1 | elasticnet | 1.418 | 0.022 | 0.278 | 0.097 |
| forecast | toyota | test1 | itransformer | 1.255 | 0.083 | 0.369 | 0.174 |
| forecast | toyota | test1 | lgbm | 0.927 | 0.279 | 0.132 | 0.039 |
| forecast | toyota | test1 | lstm | 0.999 | 0.166 | 0.077 | 0.016 |
| forecast | toyota | test1 | patchtst | 1.698 | 0.106 | 0.604 | 0.172 |
| forecast | toyota | test1 | transformer | 1.033 | 0.170 | 0.027 | 0.001 |
| forecast | toyota | test2 | elasticnet | 4.223 | -0.247 | 0.313 | 0.006 |
| forecast | toyota | test2 | itransformer | 1.903 | -0.850 | 0.318 | 0.030 |
| forecast | toyota | test2 | lgbm | 2.446 | -0.618 | 0.065 | 0.001 |
| forecast | toyota | test2 | lstm | 2.200 | -0.170 | 0.087 | 0.002 |
| forecast | toyota | test2 | patchtst | 2.779 | -0.211 | 0.496 | 0.033 |
| forecast | toyota | test2 | transformer | 2.740 | -0.325 | 0.029 | 0.000 |
| rul | calce | test | elasticnet | 112146.718 | 32514.563 | 25833.183 | 0.085 |
| rul | calce | test | itransformer | 54.010 | 4.892 | 9.655 | 0.063 |
| rul | calce | test | lgbm | 75.781 | 1.938 | 1.965 | 0.002 |
| rul | calce | test | lstm | 54.604 | -2.788 | 1.627 | 0.002 |
| rul | calce | test | patchtst | 121.213 | 10.289 | 51.092 | 0.180 |
| rul | calce | test | transformer | 61.815 | 2.065 | 1.058 | 0.001 |
| rul | nasa | test | elasticnet | 667.870 | 515.100 | 34.495 | 0.006 |
| rul | nasa | test | itransformer | 17.724 | 1.567 | 4.432 | 0.104 |
| rul | nasa | test | lgbm | 27.520 | 1.612 | 1.856 | 0.007 |
| rul | nasa | test | lstm | 24.375 | 0.957 | 3.008 | 0.036 |
| rul | nasa | test | patchtst | 20.563 | 2.233 | 5.837 | 0.112 |
| rul | nasa | test | transformer | 31.494 | 1.513 | 0.632 | 0.001 |
| rul | toyota | test1 | elasticnet | 105.969 | -14.721 | 14.285 | 0.040 |
| rul | toyota | test1 | itransformer | 73.332 | -7.245 | 15.612 | 0.073 |
| rul | toyota | test1 | lgbm | 70.154 | -14.206 | 10.935 | 0.076 |
| rul | toyota | test1 | lstm | 70.901 | -6.048 | 3.360 | 0.008 |
| rul | toyota | test1 | patchtst | 129.667 | -7.923 | 46.061 | 0.216 |
| rul | toyota | test1 | transformer | 78.129 | -5.874 | 1.843 | 0.003 |
| rul | toyota | test2 | elasticnet | 154.763 | -63.732 | 5.722 | 0.007 |
| rul | toyota | test2 | itransformer | 181.866 | -97.262 | 16.517 | 0.023 |
| rul | toyota | test2 | lgbm | 187.673 | -24.654 | 6.735 | 0.003 |
| rul | toyota | test2 | lstm | 192.176 | -63.433 | 2.966 | 0.001 |
| rul | toyota | test2 | patchtst | 293.155 | -219.215 | 33.710 | 0.025 |
| rul | toyota | test2 | transformer | 192.057 | -123.384 | 0.744 | 0.000 |
| soh | calce | test | elasticnet | 3.603 | -0.129 | 0.932 | 0.085 |
| soh | calce | test | itransformer | 3.283 | 0.149 | 1.215 | 0.167 |
| soh | calce | test | lgbm | 4.146 | 0.260 | 0.454 | 0.036 |
| soh | calce | test | lstm | 2.066 | 0.068 | 0.191 | 0.012 |
| soh | calce | test | patchtst | 8.185 | 0.272 | 3.936 | 0.242 |
| soh | calce | test | transformer | 2.945 | -0.184 | 0.077 | 0.001 |
| soh | nasa | test | elasticnet | 5.418 | -4.812 | 0.915 | 0.094 |
| soh | nasa | test | itransformer | 4.592 | 0.061 | 1.888 | 0.233 |
| soh | nasa | test | lgbm | 3.942 | 0.903 | 0.529 | 0.035 |
| soh | nasa | test | lstm | 4.223 | 0.471 | 0.276 | 0.008 |
| soh | nasa | test | patchtst | 6.256 | 0.823 | 2.115 | 0.152 |
| soh | nasa | test | transformer | 7.774 | 2.159 | 0.340 | 0.004 |
| soh | toyota | test1 | elasticnet | 1.181 | -0.074 | 0.243 | 0.096 |
| soh | toyota | test1 | itransformer | 1.061 | 0.132 | 0.331 | 0.203 |
| soh | toyota | test1 | lgbm | 0.947 | 0.269 | 0.090 | 0.015 |
| soh | toyota | test1 | lstm | 1.074 | -0.078 | 0.051 | 0.006 |
| soh | toyota | test1 | patchtst | 1.643 | -0.176 | 0.488 | 0.117 |
| soh | toyota | test1 | transformer | 0.907 | -0.026 | 0.019 | 0.001 |
| soh | toyota | test2 | elasticnet | 4.155 | 0.095 | 0.262 | 0.004 |
| soh | toyota | test2 | itransformer | 1.554 | -0.163 | 0.259 | 0.035 |
| soh | toyota | test2 | lgbm | 2.553 | -0.174 | 0.069 | 0.001 |
| soh | toyota | test2 | lstm | 2.188 | -0.266 | 0.057 | 0.001 |
| soh | toyota | test2 | patchtst | 2.676 | 0.201 | 0.434 | 0.028 |
| soh | toyota | test2 | transformer | 2.532 | -0.473 | 0.018 | 0.000 |

## Worst cells (iTransformer, mean over seeds)

| task | dataset | split | cell | rmse |
|---|---|---|---|---|
| forecast | calce | test | CS2_38 | 4.940 |
| forecast | calce | test | CS2_36 | 4.250 |
| forecast | calce | test | CS2_37 | 3.460 |
| forecast | nasa | test | B0006 | 8.360 |
| forecast | nasa | test | B0007 | 6.310 |
| forecast | nasa | test | B0018 | 4.820 |
| forecast | toyota | test1 | b2c1 | 7.340 |
| forecast | toyota | test1 | b1c20 | 3.170 |
| forecast | toyota | test1 | b2c24 | 2.800 |
| forecast | toyota | test2 | b3c38 | 3.050 |
| forecast | toyota | test2 | b3c6 | 2.600 |
| forecast | toyota | test2 | b3c25 | 2.570 |
| rul | calce | test | CS2_36 | 79.100 |
| rul | calce | test | CS2_38 | 66.810 |
| rul | calce | test | CS2_35 | 36.750 |
| rul | nasa | test | B0006 | 23.330 |
| rul | nasa | test | B0007 | 23.270 |
| rul | nasa | test | B0005 | 14.100 |
| rul | toyota | test1 | b1c2 | 283.140 |
| rul | toyota | test1 | b1c4 | 231.730 |
| rul | toyota | test1 | b1c41 | 148.940 |
| rul | toyota | test2 | b3c38 | 709.990 |
| rul | toyota | test2 | b3c16 | 500.190 |
| rul | toyota | test2 | b3c7 | 443.390 |
| soh | calce | test | CS2_36 | 4.390 |
| soh | calce | test | CS2_38 | 3.600 |
| soh | calce | test | CS2_37 | 3.060 |
| soh | nasa | test | B0006 | 6.560 |
| soh | nasa | test | B0018 | 5.280 |
| soh | nasa | test | B0007 | 3.670 |
| soh | toyota | test1 | b2c1 | 6.340 |
| soh | toyota | test1 | b1c20 | 2.750 |
| soh | toyota | test1 | b2c24 | 2.370 |
| soh | toyota | test2 | b3c6 | 3.450 |
| soh | toyota | test2 | b3c28 | 3.370 |
| soh | toyota | test2 | b3c21 | 2.460 |
