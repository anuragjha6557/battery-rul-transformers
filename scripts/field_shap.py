"""ADR-0024 A2: which field signals drive SOH estimation? LightGBM SHAP (built-in pred_contrib).

Per protocol, the ``field_final`` LightGBM F-A recipe (tuned params, feature set, lookback,
cleaning, training-cell scaler) is fitted once on the deployed fold's training cells
(NASA B0018 / CALCE CS2_38 held out; Toyota official split) through ``runner.fold_data``. The
median quantile model's SHAP values (``pred_contrib=True``) are computed on the held-out cells
and summed per input signal over its derived features (last_, mean_, delta_ of the channel).

No MLflow import: this process must never load torch next to LightGBM (OpenMP, CLAUDE.md).
Writes reports/tables/field_diag_shap.{csv,md}. Usage: uv run python scripts/field_shap.py
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

from battery_rul.models.tabular import design_matrix
from battery_rul.tasks.samples import thin_origins
from battery_rul.train.config import load_experiment, resolve_tuned_models
from battery_rul.train.runner import (
    UnitSpec,
    _make,
    dataset_ctx,
    effective_lookback,
    fold_data,
    plan_folds,
)
from battery_rul.utils import seed_everything

ROOT = Path(__file__).resolve().parents[1]
FOLD = {"nasa": "B0018", "calce": "CS2_38", "toyota": "official"}


def only_family(cfg, family: str):  # type: ignore[no-untyped-def]
    """Keep one model family before resolving tuned configs: resolution imports each model's
    module, and the torch-based ones must never load next to LightGBM (OpenMP, CLAUDE.md)."""
    from dataclasses import replace

    return replace(
        cfg, models=[m for m in cfg.models if (m.tuned or m.name).split("__")[0] == family]
    )


def base_signal(feature: str) -> str:
    return re.sub(r"^(last_|mean_|delta_|lag\d+_)", "", feature)


def main() -> None:
    rows = []
    for ds, fold in FOLD.items():
        cfg = resolve_tuned_models(only_family(load_experiment(f"field_final_{ds}"), "lgbm"))
        ctx = dataset_ctx(ds, str(ROOT / "data" / "processed"), cfg.theta)
        plan = next(p for p in plan_folds(ds, ctx.cells) if p.name == fold)
        m = next(x for x in cfg.models if x.name == "lgbm" and x.tuned_task == "soh")
        lb = effective_lookback(cfg, m)
        fd = fold_data(ctx, plan, cfg, ds, "soh", lb, str(ROOT / "data" / "processed"))
        seed_everything(0)
        model = _make(UnitSpec(ds, "soh", m, plan.name, 0, lb, "", {}), cfg)
        model.fit(thin_origins(fd.train, int(cfg.train_stride.get(ds, 1))), None)
        mid = model.quantile_levels.index(0.5)
        booster = model.quantile_[0][mid]
        for (tag, policy), ss in fd.tests.items():
            if policy != "all":
                continue
            x, names = design_matrix(ss, model.n_lags)
            contrib = booster.predict(x, pred_contrib=True)[:, :-1]  # last column = bias
            imp = pd.Series(np.abs(contrib).mean(axis=0), index=list(names))
            agg = imp.groupby(base_signal).sum()
            agg = agg / agg.sum()
            for sig, v in agg.items():
                rows.append({"protocol": ds, "split": tag, "signal": sig, "share": float(v)})
    df = pd.DataFrame(rows)
    out = ROOT / "reports" / "tables" / "field_diag_shap"
    df.to_csv(out.with_suffix(".csv"), index=False)
    lines = [
        "# Field SOH estimation: what LightGBM relies on (ADR-0024 A2)\n",
        "Share of mean |SHAP| of the median model on held-out cells, summed per input signal.\n",
    ]
    for (ds, tag), g in df.groupby(["protocol", "split"], sort=False):
        g = g.sort_values("share", ascending=False).head(8)
        lines += [f"\n## {ds} {tag}\n", "| signal | share |", "|---|---|"]
        lines += [f"| {r.signal} | {r.share:.2f} |" for r in g.itertuples(index=False)]
    out.with_suffix(".md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
