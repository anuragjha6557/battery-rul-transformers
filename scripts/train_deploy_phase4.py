"""Phase 4 deployable field models (ADR-0025 option 2 + V2): iTransformer, cell-relative features.

Mirrors ``scripts/train_deploy_field.py`` (the live recipe) without changing it: per protocol,
the ``field_rel_<protocol>`` iTransformer recipe (tuned params, lookbacks, cleaning, relative
features), seed 0, on the fold whose held-out cells are the demo cells (NASA B0018, CALCE
CS2_38, Toyota official test cells), with cross-fit sub-models and per-horizon CQR.

New here: the sub-models' inner-validation predictions are kept, and the V2 coherence settings
(ADR-0025) are fitted on them only:
* alpha for the causal EMA of the SOH estimate, tau of the decaying forecast anchor, alpha' of
  the predicted-EOL smoothing of the RUL head;
* CQR corrections for the coherent intervals (F-A, every F-B horizon, RUL).
The held-out cells are only scored (raw and V2) and never used for a choice.

Outputs ``artifacts/deploy/phase4/<protocol>/`` (gitignored): ``<task>_<k>.pt``,
``field_meta.json`` (the live format plus ``coherence``) and ``heldout_v2.csv``.

Usage: uv run python scripts/train_deploy_phase4.py [--protocols nasa calce toyota]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import field_coherence as fc
from battery_rul.serve.field import PROTOCOLS, TASKS, raw_inputs
from battery_rul.tasks.samples import thin_origins
from battery_rul.train.config import horizons_for, load_experiment, resolve_tuned_models
from battery_rul.train.runner import (
    UnitSpec,
    _make,
    average_predictions,
    dataset_ctx,
    effective_lookback,
    fold_data,
    model_ctor_params,
    plan_folds,
    pred_frame,
    unit_config,
)
from battery_rul.train.transfer import _record_dims, save_pretrained
from battery_rul.uq.conformal import cqr_correction
from battery_rul.utils import config_hash, seed_everything
from train_deploy_field import FOLD, _q_index

MODEL, SEED, ALPHA = "itransformer", 0, 0.1


def only_itransformer(cfg: Any) -> Any:
    from dataclasses import replace

    keep = [m for m in cfg.models if (m.tuned or m.name).split("__")[0] == MODEL]
    return replace(cfg, models=keep)


def train_task(cfg: Any, ctx: Any, plan: Any, ds: str, task: str, out: Path, processed: str):  # type: ignore[no-untyped-def]
    m = next(x for x in cfg.models if x.name == MODEL and x.tuned_task == task)
    lb = effective_lookback(cfg, m)
    ucfg = unit_config(cfg, ds, task, m, plan.name, SEED, lb)
    key = config_hash(ucfg)
    unit = UnitSpec(ds, task, m, plan.name, SEED, lb, key, ucfg)
    fd = fold_data(ctx, plan, cfg, ds, task, lb, processed)
    stride = int(cfg.train_stride.get(ds, 1))
    cells = fd.train.meta["cell_id"].to_numpy()
    members, inner_frames, inner_parts, epochs = [], [], [], []
    t0 = time.perf_counter()
    for i, (tr, va) in enumerate(plan.inner):
        seed_everything(SEED)
        model = _make(unit, cfg)
        va_ss = fd.train.subset(np.isin(cells, list(va)))
        tr_ss = thin_origins(fd.train.subset(np.isin(cells, list(tr))), stride)
        info = model.fit(tr_ss, va_ss)
        epochs.append(int(info.epochs or 0))
        _record_dims(model, tr_ss)
        fname = f"{task}_{i}.pt"
        save_pretrained(
            model,
            out / fname,
            model_ctor_params(m),
            lb,
            {"seed": SEED, "task": task, "inner_val": list(va), "unit_key": key},
        )
        members.append((fname, model))
        p = model.predict(va_ss)
        inner_parts.append((va_ss, p))
        inner_frames.append(pred_frame(va_ss, p, {"inner_fold": i, "inner_val": "+".join(va)}))
    secs = time.perf_counter() - t0
    levels = inner_parts[0][1].quantile_levels
    lo_i, hi_i = _q_index(levels)
    corr = {}
    for j, h in enumerate(fd.train.horizons):
        ys, los, his = [], [], []
        for ss, p in inner_parts:
            mk = ss.y_mask[:, j] & np.isfinite(ss.y[:, j])
            ys.append(ss.y[mk, j])
            los.append(p.quantiles[mk, j, lo_i])
            his.append(p.quantiles[mk, j, hi_i])
        y, lo, hi = (np.concatenate(a).astype(np.float64) for a in (ys, los, his))
        corr[str(h)] = float(cqr_correction(y, lo, hi, ALPHA))
    test_frames = []
    for (tag, policy), ss in fd.tests.items():
        if policy != "all":
            continue
        pred = average_predictions([mm.predict(ss) for _, mm in members])
        test_frames.append(pred_frame(ss, pred, {"split": tag, "origin_policy": policy}))
    info = {
        "members": [f for f, _ in members],
        "lookback": lb,
        "horizons": [int(h) for h in fd.train.horizons],
        "alpha": ALPHA,
        "cqr_correction": corr,
        "params": model_ctor_params(m),
        "tuned_from": m.tuned_from,
        "unit_key": key,
        "epochs": epochs,
        "fit_seconds": round(secs, 1),
        "n_train": len(fd.train),
    }
    print(ds, task, f"L={lb}", f"{len(members)} members", f"{secs:.0f}s", flush=True)
    return (
        info,
        fd,
        pd.concat(inner_frames, ignore_index=True),
        pd.concat(test_frames, ignore_index=True),
    )


def coherence_settings(
    inner: dict[str, pd.DataFrame], test: dict[str, pd.DataFrame]
) -> tuple[dict, pd.DataFrame]:
    """ADR-0025 V2 settings and coherent CQR corrections from inner validation; test scored."""
    a_in, a_te = fc._long(inner["soh"], True), fc._long(test["soh"], False)
    f_in, f_te = fc._long(inner["forecast"], True), fc._long(test["forecast"], False)
    r_in, r_te = fc._long(inner["rul"], True), fc._long(test["rul"], False)
    al_a, a_in, a_te = fc.smooth_soh(a_in, a_te)
    kin = ["cell_id", "inner_fold", "origin_cycle"]
    tau = fc.choose_tau(f_in, a_in, kin)
    w_in, w_te = fc.anchor(f_in, a_in, kin, tau), fc.anchor(f_te, a_te, fc.KEY, tau)
    fc.calib_forecast(w_in, w_te)
    r_in = fc.coherent_rul(r_in, w_in, kin, crossing=False)
    r_te = fc.coherent_rul(r_te, w_te, fc.KEY, crossing=False)
    al_r, r_in, r_te = fc.smooth_rul(r_in, r_te, zero_below=True)
    c_soh = fc._cqr(a_in, "lo_s", "hi_s")
    c_rul = fc._cqr(r_in, "lo_s", "hi_s")
    c_fc = {}
    for h in w_te.attrs["hz"]:
        inn = pd.DataFrame(
            {
                "y": w_in[f"y_{h}"],
                "lo_a": w_in[f"lo_a_{h}"],
                "hi_a": w_in[f"hi_a_{h}"],
                "inner_fold": 0,
            }
        ).dropna(subset=["y"])
        c_fc[str(h)] = fc._cqr(inn, "lo_a", "hi_a")
    settings = {
        "variant": "ADR-0025 V2",
        "alpha_soh": al_a,
        "tau": tau if np.isfinite(tau) else None,
        "alpha_eol": al_r,
        "cqr_correction": {"soh": {"0": c_soh}, "forecast": c_fc, "rul": {"0": c_rul}},
        "fitted_on": "cross-fit inner-validation predictions of the deployed sub-models",
    }
    cells = pd.DataFrame(fc.per_cell(a_te, w_te, r_te, {"model": MODEL}))
    return settings, cells


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--protocols", nargs="*", default=list(PROTOCOLS))
    ap.add_argument("--out", default="artifacts/deploy/phase4")
    ap.add_argument("--processed", default="data/processed")
    args = ap.parse_args()
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    for ds in args.protocols:
        out = Path(args.out) / ds
        out.mkdir(parents=True, exist_ok=True)
        cfg = resolve_tuned_models(only_itransformer(load_experiment(f"field_rel_{ds}")))
        ctx = dataset_ctx(ds, args.processed, cfg.theta)
        plan = next(p for p in plan_folds(ds, ctx.cells) if p.name == FOLD[ds])
        tasks, inner, test, prepared = {}, {}, {}, None
        for task in TASKS:
            tasks[task], fd, inner[task], test[task] = train_task(
                cfg, ctx, plan, ds, task, out, args.processed
            )
            prepared = fd.prepared
        assert prepared is not None and prepared.scaler is not None
        coh, cells = coherence_settings(inner, test)
        cells.to_csv(out / "heldout_v2.csv", index=False)
        held = cells.groupby("split")[
            [c for c in cells.columns if c.endswith(("_raw", "_coh"))]
        ].mean()
        ch = tuple(prepared.channels)
        sc = prepared.scaler
        meta = {
            "model_version": f"itransformer field, relative features + V2 ({ds}, Phase 4)",
            "protocol": ds,
            "feature_set": cfg.feature_set,
            "clean": bool(cfg.clean),
            "theta": cfg.theta,
            "channels": list(ch),
            "inputs": raw_inputs(ch),
            "scaler": {
                "mean": {c: float(sc.mean_[c]) for c in ch},
                "scale": {c: float(sc.scale_[c]) for c in ch},
            },
            "horizons": list(horizons_for(cfg, ds)),
            "cells": {
                "train": list(plan.train),
                "heldout": {t: list(c) for t, c in plan.tests},
                "inner": [[list(a), list(b)] for a, b in plan.inner],
            },
            "tasks": tasks,
            "coherence": coh,
            "heldout": {t: {k: float(v) for k, v in row.items()} for t, row in held.iterrows()},
            "ood": _ood(prepared, plan.train, ch),
            "git_sha": sha,
            "seed": SEED,
        }
        (out / "field_meta.json").write_text(json.dumps(meta, indent=2))
        print(ds, "V2:", {k: coh[k] for k in ("alpha_soh", "tau", "alpha_eol")})
        print(held.round(3).to_string())


def _ood(prepared: Any, train_cells: tuple[str, ...], channels: tuple[str, ...]) -> dict:
    """Diagonal distance (ADR-0022's choice for CALCE/Toyota), training 99th percentile."""
    x = prepared.cycles.loc[prepared.cycles["cell_id"].isin(train_cells), list(channels)]
    x = x.to_numpy(dtype=np.float64)
    mu = x.mean(axis=0)
    cov = np.diag(np.maximum(x.var(axis=0), 1e-12))
    d = np.sqrt(np.einsum("ij,jk,ik->i", x - mu, np.linalg.pinv(cov), x - mu).clip(min=0))
    return {
        "method": "diagonal",
        "mean": mu.tolist(),
        "cov": cov.tolist(),
        "threshold": float(np.quantile(d, 0.99)),
    }


if __name__ == "__main__":
    main()
