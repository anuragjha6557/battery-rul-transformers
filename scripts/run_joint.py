"""ADR-0027 runs: the joint field iTransformer (one network for SOH now, forecast and RUL).

Per protocol (the ``field_rel_<protocol>`` recipe: relative features, cleaning, folds, stride),
per fold and seed, cross-fit members are trained on joint samples (:func:`joint_samples`) with
one shared lookback, and their averaged predictions are split back into the three tasks. Each
task is logged as its own MLflow run (``predictions.parquet``, ``inner_val_predictions.parquet``,
the runner's layout), so ``scripts/field_coherence.py --experiment field_joint_l<lambda>``
scores the joint model unchanged. One MLflow experiment per consistency weight lambda.

Usage: uv run python scripts/run_joint.py --protocol nasa --lam 0 0.1 1 --seeds 0
"""

from __future__ import annotations

import argparse
import logging
import time
from dataclasses import replace
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd
import yaml

from battery_rul.models.base import Prediction, SampleSet
from battery_rul.models.joint_itransformer import joint_samples, split_prediction
from battery_rul.tasks.samples import thin_origins
from battery_rul.train.config import ModelConfig, load_experiment, resolve_tuned_models
from battery_rul.train.runner import (
    PROCESSED_DIR,
    UnitResult,
    UnitSpec,
    _log_unit,
    _make,
    average_predictions,
    compute_metrics,
    dataset_ctx,
    finished_unit_keys,
    fold_data,
    get_experiment_id,
    plan_folds,
    pred_frame,
    unit_config,
)
from battery_rul.utils import config_hash, seed_everything

TASKS = ("soh", "forecast", "rul")
LOOKBACK = {"nasa": 64, "calce": 32, "toyota": 32}  # ADR-0027: one shared lookback
log = logging.getLogger("run_joint")


def exp_name(lam: float) -> str:
    return f"field_joint_l{lam:g}"


TUNED = Path("configs/tuned/field_joint_itransformer__joint.yaml")  # ADR-0028


def tuned_joint() -> dict:
    return yaml.safe_load(TUNED.read_text())


def joint_lookback(ds: str, tuned: bool) -> int:
    """ADR-0028: Toyota uses the tuned lookback; NASA/CALCE keep protocol lookbacks."""
    if tuned and ds == "toyota":
        return int(tuned_joint()["params"]["lookback"])
    return LOOKBACK[ds]


def joint_model_cfg(cfg, lam: float, lb: int, tuned: bool = False) -> ModelConfig:  # type: ignore[no-untyped-def]
    if tuned:  # ADR-0028: field-tuned joint parameters, lambda included
        t = tuned_joint()
        params = {**t["params"], "lookback": lb}
        return ModelConfig(name="joint_itransformer", params=params, tuned_from=t["tuned_from"])
    fc = next(m for m in cfg.models if m.name == "itransformer" and m.tuned_task == "forecast")
    params = {**fc.params, "lookback": lb, "consistency": float(lam)}
    return ModelConfig(name="joint_itransformer", params=params, tuned_from=fc.tuned_from)


def _keys(ss: SampleSet) -> list[tuple[str, int]]:
    return list(zip(ss.meta.cell_id.astype(str), ss.meta.origin_cycle.astype(int), strict=True))


def to_task(j: SampleSet, pj: dict[str, Prediction], task: str, ss: SampleSet) -> Prediction:
    """Rows of the joint prediction for ``task`` in the order of that task's SampleSet."""
    at = {k: i for i, k in enumerate(_keys(j))}
    idx = np.array([at[k] for k in _keys(ss)])
    p = pj[task]
    q = p.quantiles[idx] if p.quantiles is not None else None
    return Prediction(point=p.point[idx], quantiles=q, quantile_levels=p.quantile_levels)


def run_unit(
    cfg, ctx, plan, ds: str, lam: float, seed: int, processed: str, tuned: bool = False
) -> dict:  # type: ignore[no-untyped-def]
    lb = joint_lookback(ds, tuned)
    m = joint_model_cfg(cfg, lam, lb, tuned)
    fds = {t: fold_data(ctx, plan, cfg, ds, t, lb, processed) for t in TASKS}
    train = joint_samples(fds["soh"].train, fds["forecast"].train, fds["rul"].train)
    jkey = config_hash({**unit_config(cfg, ds, "joint", m, plan.name, seed, lb)})
    unit = UnitSpec(ds, "forecast", m, plan.name, seed, lb, jkey, {})
    stride = int(cfg.train_stride.get(ds, 1))
    cells = train.meta.cell_id.to_numpy()
    subs, bvl = [], []
    t0 = time.perf_counter()
    for tr, va in plan.inner:
        seed_everything(seed)
        model = _make(unit, cfg)
        va_ss = train.subset(np.isin(cells, list(va)))
        info = model.fit(thin_origins(train.subset(np.isin(cells, list(tr))), stride), va_ss)
        bvl.append(info.best_val_loss)
        subs.append((model, va_ss, "+".join(va)))
    fit_s = time.perf_counter() - t0
    n_h = len(train.horizons) - 2

    results = {}
    for task in TASKS:
        fd = fds[task]
        metrics = {
            "fit_seconds": fit_s,
            "n_sub_models": float(len(subs)),
            "n_train": float(len(train)),
            "best_val_loss_mean": float(np.mean(bvl)),
        }
        frames = []
        for (tag, policy), ss in fd.tests.items():
            if any((tag, policy) not in fds[t].tests for t in TASKS):
                continue  # e.g. no RUL origins at start points
            jt = joint_samples(*(fds[t].tests[(tag, policy)] for t in TASKS))
            pj = split_prediction(average_predictions([s.predict(jt) for s, _, _ in subs]), n_h)
            pred = to_task(jt, pj, task, ss)
            for kind, mm in compute_metrics(ss, pred, fd.y_smooth.get((tag, policy))).items():
                for name, v in mm.items():
                    metrics[f"{tag}/{policy}/{kind}/{name}"] = v
            frames.append(pred_frame(ss, pred, {"split": tag, "origin_policy": policy}))
        tcells = fd.train.meta.cell_id.to_numpy()
        inner = []
        for i, (s, va_ss, label) in enumerate(subs):
            t_va = fd.train.subset(np.isin(tcells, label.split("+")))
            pj = split_prediction(s.predict(va_ss), n_h)
            inner.append(
                pred_frame(
                    t_va, to_task(va_ss, pj, task, t_va), {"inner_fold": i, "inner_val": label}
                )
            )
        ucfg = {**unit_config(cfg, ds, task, m, plan.name, seed, lb), "joint": True}
        tunit = UnitSpec(ds, task, m, plan.name, seed, lb, config_hash(ucfg), ucfg)
        res = UnitResult(
            tunit.key,
            "ok",
            metrics=metrics,
            predictions=pd.concat(frames, ignore_index=True),
            inner_val=pd.concat(inner, ignore_index=True),
        )
        results[task] = (tunit, res)
    print(f"{ds} {plan.name} lam={lam:g} s{seed}: {fit_s:.0f}s", flush=True)
    return results


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--protocol", required=True, choices=list(LOOKBACK))
    ap.add_argument("--lam", nargs="+", type=float, default=[0.0, 0.1, 1.0])
    ap.add_argument("--seeds", nargs="+", type=int, default=[0])
    ap.add_argument("--tuned", action="store_true", help="ADR-0028 field-tuned parameters")
    args = ap.parse_args()
    ds = args.protocol
    cfg = load_experiment(f"field_rel_{ds}")
    cfg = replace(cfg, models=[m for m in cfg.models if (m.tuned or "").startswith("itransformer")])
    cfg = resolve_tuned_models(cfg)
    processed = str(PROCESSED_DIR)
    ctx = dataset_ctx(ds, processed, cfg.theta)
    mlflow.set_tracking_uri(cfg.tracking_uri)
    lams = [float(tuned_joint()["params"]["consistency"])] if args.tuned else args.lam
    lb = joint_lookback(ds, args.tuned)
    for lam in lams:
        name = "field_joint_tuned" if args.tuned else exp_name(lam)
        exp_id = get_experiment_id(name, cfg.tracking_uri)
        done = finished_unit_keys(exp_id)
        for seed in args.seeds:
            for plan in plan_folds(ds, ctx.cells):
                m = joint_model_cfg(cfg, lam, lb, args.tuned)
                keys = [
                    config_hash({**unit_config(cfg, ds, t, m, plan.name, seed, lb), "joint": True})
                    for t in TASKS
                ]
                if all(k in done for k in keys):
                    continue
                res_all = run_unit(cfg, ctx, plan, ds, lam, seed, processed, args.tuned)
                for tunit, res in res_all.values():
                    _log_unit(tunit, res, cfg, ctx.cells, exp_id)


if __name__ == "__main__":
    main()
