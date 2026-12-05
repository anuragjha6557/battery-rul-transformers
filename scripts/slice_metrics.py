"""Life-stage slices of error, coverage and RUL optimism (post hoc; no training).

Reads each benchmark unit's stored ``predictions.parquet`` (held-out cells) and
``inner_val_predictions.parquet`` (cross-fit inner validation, for CQR) from MLflow, calibrates
with the deployed per-horizon CQR rule and scores every run per life stage
(:mod:`battery_rul.eval.slices`). Runs are summarised as the mean over seeds, like the
published tables; the ``all`` row therefore reproduces the runner's ``overall`` metric.

Settings:
* ``lab``   experiment ``benchmark`` (measured SOH history as input);
* ``field`` experiment ``field_final`` (BMS signals only, ADR-0020).

Usage: uv run python scripts/slice_metrics.py [--setting lab field]
Writes reports/tables/slices_<setting>.csv (every run) and slices_<setting>.md (summary).
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import mlflow
import pandas as pd

from battery_rul.eval.slices import STAGES, calibrate_cqr, slice_metrics, usable
from battery_rul.uq.metrics_uq import wide_to_long

ALPHA = 0.1
HEADLINE_H = 50
SETTINGS = {
    "lab": ("benchmark", ("itransformer", "itransformer_sc", "lgbm", "lstm", "patchtst")),
    "field": ("field_final", ("itransformer", "lgbm", "lstm", "patchtst")),
}
OUT = Path("reports/tables")
NAMES = {
    "itransformer": "iTransformer",
    "itransformer_sc": "iTransformer-SC",
    "lgbm": "LightGBM",
    "lstm": "LSTM",
    "patchtst": "PatchTST",
}


def _artifact(run_id: str, name: str) -> pd.DataFrame | None:
    try:
        return pd.read_parquet(
            mlflow.artifacts.download_artifacts(run_id=run_id, artifact_path=name)
        )
    except Exception:
        return None


def collect(experiment: str, models: tuple[str, ...]) -> pd.DataFrame:
    runs = mlflow.search_runs(experiment_names=[experiment], max_results=10000)
    runs = runs[runs["tags.unit_key"].notna() & runs["params.model"].isin(models)]
    rows = []
    for _, r in runs.iterrows():
        p = _artifact(r.run_id, "predictions.parquet")
        iv = _artifact(r.run_id, "inner_val_predictions.parquet")
        if p is None or iv is None:
            continue
        task = r["params.task"]
        try:
            test = usable(wide_to_long(p[p.origin_policy == "all"], ALPHA))
            inner = usable(wide_to_long(iv, ALPHA))
        except ValueError:  # point-only model: no interval
            continue
        if task == "forecast":
            test, inner = (d[d.horizon == HEADLINE_H] for d in (test, inner))
        if test.empty or inner.empty:
            continue
        d = calibrate_cqr(inner, test, ALPHA)
        for split, g in d.groupby("split"):
            t = slice_metrics(g, task)
            t.insert(0, "seed", r["params.seed"])
            t.insert(0, "model", r["params.model"])
            t.insert(0, "task", task)
            t.insert(0, "split", split)
            t.insert(0, "dataset", r["params.dataset"])
            t.insert(0, "run_id", r.run_id)
            rows.append(t)
    return pd.concat(rows, ignore_index=True)


def _where(d: str, s: str) -> str:
    return d.upper() if d in ("nasa", "calce") else f"Toyota {s}"


def summary_md(res: pd.DataFrame, setting: str) -> str:
    keys = ["task", "dataset", "split", "model", "stage"]
    m = res.groupby(keys, observed=True).mean(numeric_only=True).reset_index()
    lines = [f"## Life-stage slices: {setting} setting\n"]
    for task, title, cols in (
        ("soh", "SOH estimation (F-A)", ("rmse", "coverage", "useful_share")),
        ("forecast", f"Forecast h = {HEADLINE_H}", ("rmse", "coverage", "useful_share")),
        ("rul", "RUL", ("mae", "optimistic_rate", "coverage")),
    ):
        t = m[m.task == task]
        if t.empty:
            continue
        unit = {"rmse": "RMSE %SOH", "mae": "MAE cycles", "coverage": "coverage"}
        unit |= {"useful_share": "useful", "optimistic_rate": "optimistic"}
        hdr = " | ".join(f"{st} {unit[c]}" for st in ("all", *STAGES) for c in cols[:2])
        lines += [f"\n### {title}\n", f"| Data | Model | {hdr} |"]
        lines.append("|---|---|" + "---|" * (2 * (len(STAGES) + 1)))
        for (ds, sp, mo), g in t.groupby(["dataset", "split", "model"]):
            g = g.set_index("stage")
            cells = []
            for st in ("all", *STAGES):
                for c in cols[:2]:
                    v = g[c].get(st) if st in g.index else None
                    fmt = "{:.0f}" if c == "mae" else "{:.2f}"
                    cells.append("" if v is None or pd.isna(v) else fmt.format(v))
            lines.append(f"| {_where(ds, sp)} | {NAMES.get(mo, mo)} | " + " | ".join(cells) + " |")
    lines.append(
        "\nLife stage = origin cycle / EOL cycle (early < 0.3 ≤ mid < 0.7 ≤ late), evaluation "
        "only. Coverage: 90 % CQR intervals calibrated on inner-validation cells. Optimistic = "
        "share of RUL predictions above the true RUL. Metrics pool all windows of a split (the "
        "runner's logged `overall` metric), then average over seeds; the headline tables average "
        "per-cell errors instead, so Toyota `all` values differ slightly from them. Generated by "
        "`scripts/slice_metrics.py`.\n"
    )
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--setting", nargs="*", default=list(SETTINGS), choices=list(SETTINGS))
    args = ap.parse_args()
    mlflow.set_tracking_uri(
        os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{Path.cwd() / 'mlflow.db'}")
    )
    for setting in args.setting:
        experiment, models = SETTINGS[setting]
        res = collect(experiment, models)
        res.to_csv(OUT / f"slices_{setting}.csv", index=False)
        md = summary_md(res, setting)
        (OUT / f"slices_{setting}.md").write_text(md)
        print(md)


if __name__ == "__main__":
    main()
