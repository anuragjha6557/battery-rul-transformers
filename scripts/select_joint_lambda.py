"""ADR-0027 lambda choice: per protocol, on seed 0's cross-fit inner-validation predictions only.

Criterion: lowest mean rank over (F-A RMSE, F-B h50 RMSE, RUL MAE), ties to the larger lambda.
Writes reports/tables/joint_lambda.md and .csv.

Usage: uv run python scripts/select_joint_lambda.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from field_coherence import _art
from run_joint import exp_name

LAMS, OUT = (0.0, 0.1, 1.0), Path("reports/tables/joint_lambda")
COLS = {"soh": ("h0", "rmse"), "forecast": ("h50", "rmse"), "rul": ("h0", "mae")}


def score(frames: list[pd.DataFrame], h: str, kind: str) -> float:
    d = pd.concat(frames, ignore_index=True)
    mk = d[f"y_mask_{h}"].astype(bool) & np.isfinite(d[f"y_{h}"])
    e = d.loc[mk, f"point_{h}"] - d.loc[mk, f"y_{h}"]
    return float(np.sqrt(np.mean(e**2)) if kind == "rmse" else np.mean(np.abs(e)))


def main() -> None:
    mlflow.set_tracking_uri(
        os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{Path.cwd() / 'mlflow.db'}")
    )
    rows = []
    for lam in LAMS:
        R = mlflow.search_runs(experiment_names=[exp_name(lam)], max_results=10000)
        R = R[(R["status"] == "FINISHED") & (R["params.seed"] == "0")]
        for ds, g in R.groupby("params.dataset"):
            row = {"dataset": ds, "lam": lam, "n_folds": g["params.fold"].nunique()}
            for task, (h, kind) in COLS.items():
                fr = [
                    _art(i, "inner_val_predictions.parquet")
                    for i in g[g["params.task"] == task].run_id
                ]
                row[f"{task}_{kind}"] = score([f for f in fr if f is not None], h, kind)
            rows.append(row)
    df = pd.DataFrame(rows)
    mets = [f"{t}_{k}" for t, (_, k) in COLS.items()]
    df["mean_rank"] = df.groupby("dataset")[mets].rank(method="min").mean(axis=1)
    best = df.sort_values(["mean_rank", "lam"], ascending=[True, False]).groupby("dataset").head(1)
    df["chosen"] = df.index.isin(best.index)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT.with_suffix(".csv"), index=False)
    md = "# ADR-0027 lambda choice (seed 0, inner validation only)\n\n" + df.to_markdown(
        index=False, floatfmt=".4f"
    )
    OUT.with_suffix(".md").write_text(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
