"""ADR-0024 A4: Toyota field learning curve (is the field setting data-limited?).

For each model family, task (F-A soh, F-B forecast), training-set size n in {10, 20} and seed in
{0, 1, 2}: draw n of the 41 official training cells (nested per seed: the 10 are the first 10 of
the seed's permutation, the 20 its first 20), build the fold with the runner's own data path
(``runner.fold_data``: cleaning, scaler fitted on the subset only, windows), fit the cross-fit
sub-models on 5 grouped inner folds of the subset, and score the official test1/test2 cells
with ``runner.compute_metrics``, exactly as ``runner._execute_unit`` does. The 41-cell point is
the existing ``field_final`` runs (read, not rerun).

Results go to the separate MLflow experiment ``field_lc`` (existing experiments are untouched).
Resumable: a unit whose key is already logged there is skipped.

OpenMP isolation (CLAUDE.md): run LightGBM and the torch families in separate invocations.

Usage:
  uv run python scripts/field_learning_curve.py --models lgbm
  uv run python scripts/field_learning_curve.py --models itransformer lstm
"""

from __future__ import annotations

import argparse
import multiprocessing as mp
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from battery_rul.splits.toyota import grouped_kfold
from battery_rul.tasks.samples import thin_origins
from battery_rul.train.config import default_tracking_uri, load_experiment, resolve_tuned_models
from battery_rul.train.runner import (
    FoldPlan,
    UnitSpec,
    _make,
    average_predictions,
    compute_metrics,
    dataset_ctx,
    effective_lookback,
    fold_data,
    plan_folds,
    pred_frame,
    unit_config,
)
from battery_rul.utils import config_hash, seed_everything

EXPERIMENT = "field_lc"
SIZES = (10, 20)
SEEDS = (0, 1, 2)
TASKS = ("soh", "forecast")


def only_family(cfg, family: str):  # type: ignore[no-untyped-def]
    """Keep one model family before resolving tuned configs: resolution imports each model's
    module, and the torch-based ones must never load next to LightGBM (OpenMP, CLAUDE.md)."""
    from dataclasses import replace

    return replace(
        cfg, models=[m for m in cfg.models if (m.tuned or m.name).split("__")[0] == family]
    )


def subset_plan(base: FoldPlan, n: int, seed: int) -> FoldPlan:
    perm = np.random.default_rng(seed).permutation(sorted(base.train))
    sub = tuple(sorted(str(c) for c in perm[:n]))
    return FoldPlan(
        f"official_n{n}_s{seed}", sub, base.tests, tuple(grouped_kfold(sub, k=5, seed=0))
    )


def train_unit(job: tuple[str, str, int, int, str]) -> tuple[dict[str, float], list[pd.DataFrame]]:
    """Fit the cross-fit sub-models of one learning-curve unit and score the test cells.

    Runs in a fresh spawned process for LightGBM (OpenMP isolation: the parent's MLflow logging
    can load torch, whose libomp crashes LightGBM's)."""
    name, task, n, seed, processed = job
    cfg = resolve_tuned_models(only_family(load_experiment("field_final_toyota"), name))
    ctx = dataset_ctx("toyota", processed, cfg.theta)
    plan = subset_plan(plan_folds("toyota", ctx.cells)[0], n, seed)
    m = next(x for x in cfg.models if x.name == name and x.tuned_task == task)
    lb = effective_lookback(cfg, m)
    unit = UnitSpec("toyota", task, m, plan.name, seed, lb, "", {})
    stride = int(cfg.train_stride.get("toyota", 1))
    fd = fold_data(ctx, plan, cfg, "toyota", task, lb, processed)
    cells = fd.train.meta["cell_id"].to_numpy()
    t0 = time.perf_counter()
    subs = []
    for tr, va in plan.inner:
        seed_everything(seed)
        model = _make(unit, cfg)
        va_ss = fd.train.subset(np.isin(cells, list(va)))
        tr_ss = thin_origins(fd.train.subset(np.isin(cells, list(tr))), stride)
        model.fit(tr_ss, va_ss)
        subs.append(model)
    metrics: dict[str, float] = {"fit_seconds": time.perf_counter() - t0}
    frames = []
    for (tag, policy), ss in fd.tests.items():
        pred = average_predictions([mm.predict(ss) for mm in subs])
        for kind, mm in compute_metrics(ss, pred, fd.y_smooth.get((tag, policy))).items():
            for k, v in mm.items():
                metrics[f"{tag}/{policy}/{kind}/{k}"] = float(v)
        frames.append(pred_frame(ss, pred, {"split": tag, "origin_policy": policy}))
    return metrics, frames


def main() -> None:
    import mlflow

    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=[])
    ap.add_argument("--summarize", action="store_true", help="only write the summary table")
    ap.add_argument("--processed", default="data/processed")
    args = ap.parse_args()
    if args.summarize:
        summarize()
        return
    isolate = any(x in {"lgbm", "elasticnet"} for x in args.models)

    raw = load_experiment("field_final_toyota")
    cfg = (
        resolve_tuned_models(raw)
        if not isolate
        else resolve_tuned_models(only_family(raw, args.models[0]))
    )
    ctx = dataset_ctx("toyota", args.processed, cfg.theta)
    base = plan_folds("toyota", ctx.cells)[0]
    mlflow.set_tracking_uri(default_tracking_uri())
    mlflow.set_experiment(EXPERIMENT)
    done = set()
    exp = mlflow.get_experiment_by_name(EXPERIMENT)
    if exp is not None:
        r = mlflow.search_runs([exp.experiment_id], max_results=10000)
        if not r.empty and "tags.unit_key" in r:
            done = set(r.loc[r["status"] == "FINISHED", "tags.unit_key"].dropna())

    for name in args.models:
        for task in TASKS:
            m = next(x for x in cfg.models if x.name == name and x.tuned_task == task)
            lb = effective_lookback(cfg, m)
            for n in SIZES:
                for seed in SEEDS:
                    plan = subset_plan(base, n, seed)
                    ucfg = {
                        **unit_config(cfg, "toyota", task, m, plan.name, seed, lb),
                        "train_cells": list(plan.train),
                        "lc_n": n,
                    }
                    key = config_hash(ucfg)
                    if key in done:
                        print("skip (done)", name, task, n, seed)
                        continue
                    job = (name, task, n, seed, args.processed)
                    if isolate:
                        with ProcessPoolExecutor(
                            max_workers=1, mp_context=mp.get_context("spawn"), max_tasks_per_child=1
                        ) as ex:
                            metrics, frames = ex.submit(train_unit, job).result()
                    else:
                        metrics, frames = train_unit(job)
                    with mlflow.start_run(
                        run_name=f"toyota/{task}/{name}/n{n}/s{seed}",
                        tags={"unit_key": key, "dataset": "toyota", "task": task},
                    ):
                        mlflow.log_params(
                            {
                                "model": name,
                                "task": task,
                                "dataset": "toyota",
                                "seed": seed,
                                "n_train_cells": n,
                                "lookback": lb,
                                "fold": plan.name,
                            }
                        )
                        mlflow.log_metrics(metrics)
                        with tempfile.TemporaryDirectory() as tmp:
                            pp = Path(tmp) / "predictions.parquet"
                            pd.concat(frames, ignore_index=True).to_parquet(pp, index=False)
                            mlflow.log_artifact(str(pp))
                    key_m = "test1/all/overall/" + ("rmse" if task == "soh" else "rmse_h50")
                    print(
                        name,
                        task,
                        f"n={n}",
                        f"seed={seed}",
                        f"{metrics['fit_seconds']:.0f}s",
                        key_m,
                        round(metrics.get(key_m, float("nan")), 3),
                        flush=True,
                    )


def summarize() -> None:
    """Write reports/tables/field_lc.{csv,md}: test1/test2 error vs training cells.

    10 and 20 cells from experiment ``field_lc``; 41 cells = the existing ``field_final`` runs
    with the same seeds (0-2) and the same runner metric (pooled ``overall``)."""
    import mlflow

    mlflow.set_tracking_uri(default_tracking_uri())
    rows = []
    for exp in (EXPERIMENT, "field_final"):
        r = mlflow.search_runs(experiment_names=[exp], max_results=10000)
        r = r[r["tags.unit_key"].notna() & (r["params.dataset"] == "toyota")]
        r = r[r["params.model"].isin(["lgbm", "lstm", "itransformer"])]
        r = r[r["params.task"].isin(TASKS) & r["params.seed"].isin([str(s) for s in SEEDS])]
        for _, x in r.iterrows():
            n = int(x["params.n_train_cells"]) if exp == EXPERIMENT else 41
            met = "rmse" if x["params.task"] == "soh" else "rmse_h50"
            for split in ("test1", "test2"):
                rows.append(
                    {
                        "model": x["params.model"],
                        "task": x["params.task"],
                        "n": n,
                        "seed": int(x["params.seed"]),
                        "split": split,
                        "rmse": x.get(f"metrics.{split}/all/overall/{met}"),
                    }
                )
    df = pd.DataFrame(rows)
    out = Path("reports/tables/field_lc")
    df.to_csv(out.with_suffix(".csv"), index=False)
    t = df.groupby(["task", "split", "model", "n"]).rmse.agg(["mean", "std"]).round(3)
    lines = [
        "# Toyota field learning curve (ADR-0024 A4)\n",
        "RMSE % SOH (F-A: soh; F-B: forecast h = 50), runner's pooled overall metric, mean ± sd "
        "over seeds 0-2 (training-cell subsets drawn per seed). 41 = all official training "
        "cells (`field_final`).\n",
    ]
    for (task, split), g in t.groupby(level=[0, 1]):
        lines += [
            f"\n## {task} {split}\n",
            "| model | 10 cells | 20 cells | 41 cells |",
            "|---|---|---|---|",
        ]
        for model, gm in g.groupby(level=2):

            def cell(n: int, gm: pd.DataFrame = gm, k: tuple = (task, split, model)) -> str:
                key = (*k, n)
                return (
                    f"{gm.loc[key, 'mean']:.2f} ± {gm.loc[key, 'std']:.2f}"
                    if key in gm.index
                    else ""
                )

            cells = [cell(n) for n in (10, 20, 41)]
            lines.append(f"| {model} | " + " | ".join(cells) + " |")
    out.with_suffix(".md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
