"""ADR-0024 Stage A diagnostics: signal audit (A1) and error decomposition (A3). No training.

A1, per field input signal of each protocol (inputs of the deployed field model), on cleaned
inputs (``data.cleaning.clean_inputs``):
* noise-to-trend: std of residuals around a centred 11-cycle rolling median / range of that
  median over the cell's life (evaluation-side smoothing; median over cells);
* health signal: per-cell Spearman rho with measured SOH (median, IQR, sign agreement);
* Toyota batch drift: standardised mean difference of per-cell medians, test1 and test2 vs train.

A3, from stored ``field_final`` test predictions (every model, task, seed), per cell:
* bias (mean signed error), variance part (std of the prediction around its own centred
  11-origin rolling mean), RMSE, and the share of MSE explained by that fast variance.

Writes reports/tables/field_diag_signals.{csv,md} and field_diag_errors.{csv,md}.
Usage: uv run python scripts/field_diagnostics.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd

from battery_rul.data.cleaning import clean_inputs
from battery_rul.splits.toyota import official_split
from battery_rul.tasks.samples import merge_field_features
from battery_rul.train.runner import dataset_ctx
from battery_rul.uq.metrics_uq import wide_to_long

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "tables"
WIN = 11
PROTOCOLS = ("nasa", "calce", "toyota")
MODELS = ("itransformer", "lstm", "lgbm", "transformer", "patchtst", "elasticnet")


def _spearman(a: pd.Series, b: pd.Series) -> float:
    ok = a.notna() & b.notna()
    if ok.sum() < 10 or a[ok].nunique() < 3:
        return np.nan
    return float(a[ok].rank().corr(b[ok].rank()))


def signal_audit() -> pd.DataFrame:
    rows = []
    for ds in PROTOCOLS:
        meta = json.loads(
            (ROOT / "artifacts" / "deploy_field" / ds / "field_meta.json").read_text()
        )
        sigs = [c for c in meta["inputs"] if c != "cycle_idx"]
        ctx = dataset_ctx(ds, str(ROOT / "data" / "processed"), 0.8)
        cyc = merge_field_features(
            ctx.cycles, pd.read_parquet(ROOT / "data/processed" / ds / "field_features.parquet")
        )
        cyc, _ = clean_inputs(cyc)
        split = official_split(ctx.cells) if ds == "toyota" else {}
        per = []
        for cell, g in cyc.groupby("cell_id"):
            g = g.sort_values("cycle_idx")
            for s in sigs:
                if s not in g:
                    continue
                x = pd.to_numeric(g[s], errors="coerce")
                trend = x.rolling(WIN, center=True, min_periods=3).median()
                rng = trend.max() - trend.min()
                ntr = (
                    float((x - trend).std() / rng)
                    if rng and np.isfinite(rng) and rng > 0
                    else np.nan
                )
                per.append(
                    {
                        "cell": str(cell),
                        "signal": s,
                        "ntr": ntr,
                        "rho": _spearman(x, g["soh"]),
                        "median": float(x.median()),
                    }
                )
        per = pd.DataFrame(per)
        for s, g in per.groupby("signal"):
            rho = g.rho.dropna()
            sign = np.sign(rho.median()) if len(rho) else 0
            row = {
                "protocol": ds,
                "signal": s,
                "noise_to_trend": g.ntr.median(),
                "rho_median": rho.median(),
                "rho_iqr": rho.quantile(0.75) - rho.quantile(0.25) if len(rho) else np.nan,
                "rho_sign_agree": float((np.sign(rho) == sign).mean()) if len(rho) else np.nan,
                "n_cells": int(g.cell.nunique()),
            }
            if split:
                med = g.set_index("cell")["median"]
                tr = med.reindex(split["train"]).dropna()
                for tag in ("test1", "test2"):
                    te = med.reindex(split[tag]).dropna()
                    sd = np.sqrt((tr.var() + te.var()) / 2)
                    row[f"drift_{tag}_smd"] = (
                        float((te.mean() - tr.mean()) / sd) if sd > 0 else np.nan
                    )
            rows.append(row)
    return pd.DataFrame(rows)


def error_decomposition() -> pd.DataFrame:
    mlflow.set_tracking_uri(
        os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{ROOT / 'mlflow.db'}")
    )
    R = mlflow.search_runs(experiment_names=["field_final"], max_results=10000)
    R = R[R["tags.unit_key"].notna() & R["params.model"].isin(MODELS)]
    rows = []
    for _, r in R.iterrows():
        try:
            p = pd.read_parquet(
                mlflow.artifacts.download_artifacts(
                    run_id=r.run_id, artifact_path="predictions.parquet"
                )
            )
        except Exception:
            continue
        task = r["params.task"]
        d = wide_to_long(p[p.origin_policy == "all"], None)
        h = (
            0
            if task != "forecast"
            else (
                50
                if 50 in set(d.horizon)
                else int(sorted(d.horizon.unique())[len(d.horizon.unique()) // 2])
            )
        )
        d = d[(d.horizon == h) & d["mask"].astype(bool) & np.isfinite(d.y) & np.isfinite(d.point)]
        if task == "rul":
            d = d[d.y > 0]
        scale = 1.0 if task == "rul" else 100.0
        for (cell, split), g in d.groupby(["cell_id", "split"]):
            g = g.sort_values("origin_cycle")
            e = (g.point - g.y) * scale
            fast = (g.point - g.point.rolling(WIN, center=True, min_periods=3).mean()) * scale
            mse = float(np.mean(e**2))
            rows.append(
                {
                    "model": r["params.model"],
                    "dataset": r["params.dataset"],
                    "split": split,
                    "task": task,
                    "seed": r["params.seed"],
                    "cell": cell,
                    "rmse": np.sqrt(mse),
                    "bias": float(e.mean()),
                    "fast_std": float(fast.std()),
                    "fast_share": float(np.mean(fast**2) / mse) if mse > 0 else np.nan,
                }
            )
    return pd.DataFrame(rows)


def md(df: pd.DataFrame) -> str:
    """Markdown table without the optional ``tabulate`` dependency."""

    def f(v: object) -> str:
        return f"{v:.3f}" if isinstance(v, float) else str(v)

    rows = ["| " + " | ".join(map(str, df.columns)) + " |", "|" + "---|" * len(df.columns)]
    rows += ["| " + " | ".join(f(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(rows)


def main() -> None:
    sig = signal_audit()
    sig.to_csv(OUT / "field_diag_signals.csv", index=False)
    lines = [
        "# Field signal audit (ADR-0024 A1)\n",
        "Noise-to-trend: residual std around an 11-cycle rolling median / range of that median "
        "(lower = cleaner). rho: per-cell Spearman with measured SOH. Drift: standardised mean "
        "difference of per-cell medians vs train (Toyota).\n",
    ]
    for ds, g in sig.groupby("protocol", sort=False):
        cols = ["signal", "noise_to_trend", "rho_median", "rho_iqr", "rho_sign_agree"] + [
            c for c in g.columns if c.startswith("drift") and g[c].notna().any()
        ]
        lines += [f"\n## {ds}\n", "| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        for r in g.sort_values("noise_to_trend").itertuples(index=False):
            dct = r._asdict()
            lines.append(
                "| "
                + " | ".join(str(dct[c]) if c == "signal" else f"{dct[c]:.2f}" for c in cols)
                + " |"
            )
    (OUT / "field_diag_signals.md").write_text("\n".join(lines) + "\n")

    err = error_decomposition()
    err.to_csv(OUT / "field_diag_errors.csv", index=False)
    s = (
        err.groupby(["task", "dataset", "split", "model"])[
            ["rmse", "bias", "fast_std", "fast_share"]
        ]
        .mean()
        .round(3)
    )
    worst = (
        err[err.model == "itransformer"]
        .groupby(["task", "dataset", "split", "cell"])
        .rmse.mean()
        .groupby(level=[0, 1, 2], group_keys=False)
        .nlargest(3)
        .round(2)
    )
    (OUT / "field_diag_errors.md").write_text(
        "# Field error decomposition (ADR-0024 A3)\n\n"
        "Units: % SOH (soh, forecast h50), cycles (rul). "
        "fast_share = share of the MSE explained by prediction movement around its own 11-origin "
        "rolling mean (variance that smoothing can remove).\n\n"
        + md(s.reset_index())
        + "\n\n## Worst cells (iTransformer, mean over seeds)\n\n"
        + md(worst.reset_index())
        + "\n"
    )
    print((OUT / "field_diag_signals.md").read_text())
    print((OUT / "field_diag_errors.md").read_text()[:6000])


if __name__ == "__main__":
    main()
