"""Error and interval metrics sliced by life stage (post hoc, stored predictions only).

Life stage of a prediction = origin cycle / the cell's EOL cycle (first sustained crossing of
80 % SOH, ADR-0005), binned into early [0, 0.3), mid [0.3, 0.7) and late [0.7, 1]. The EOL is
hindsight information and is used **only to group the evaluation**, never as an input. Rows
without an EOL (censored cells) get no stage and are only counted in ``all``.

Per (stage) the functions report:

* SOH / forecast: RMSE (%SOH), CQR coverage, mean width (%SOH), share of useful intervals
  (ADR-0019: width < 50 % of the predicted distance to 80 % SOH);
* RUL: MAE and mean signed error (cycles), **optimistic rate** = share of predictions above
  the true RUL (``e = pred - true > 0``, the dangerous direction; ``eval.metrics.rul_errors``),
  CQR coverage and width (cycles).

Intervals use the deployed rule: one additive CQR correction per horizon from the cross-fit
inner-validation predictions (``uq.conformal.cqr_correction``), so no test cell calibrates.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from battery_rul.uq.conformal import cqr_correction

STAGES: tuple[str, ...] = ("early", "mid", "late")
STAGE_EDGES: tuple[float, ...] = (0.0, 0.3, 0.7, 1.0)
THETA = 0.8
USEFUL_FRAC = 0.5


def life_stage(origin_cycle: pd.Series, eol_cycle: pd.Series) -> pd.Series:
    """'early' / 'mid' / 'late' by origin / EOL; NaN when the EOL is unknown or not positive."""
    eol = eol_cycle.astype(float).where(eol_cycle.astype(float) > 0)
    frac = (origin_cycle.astype(float) / eol).clip(lower=0.0, upper=1.0)
    stage = pd.cut(frac, list(STAGE_EDGES), labels=list(STAGES), right=False, include_lowest=True)
    stage = stage.astype(object)
    stage[frac >= 1.0] = "late"  # right=False leaves exactly 1.0 out of the last bin
    return stage.where(frac.notna())


def usable(d: pd.DataFrame) -> pd.DataFrame:
    """Rows with a target and a finite interval; lo <= hi enforced (``wide_to_long`` frame)."""
    m = d["mask"].astype(bool) & np.isfinite(d["y"]) & np.isfinite(d["lo"]) & np.isfinite(d["hi"])
    d = d[m].copy()
    d["lo"], d["hi"] = np.fmin(d["lo"], d["hi"]), np.fmax(d["lo"], d["hi"])
    return d


def calibrate_cqr(inner: pd.DataFrame, test: pd.DataFrame, alpha: float) -> pd.DataFrame:
    """``test`` with ``lo_c`` / ``hi_c``: one CQR correction per horizon from ``inner``."""
    out = []
    for h, te in test.groupby("horizon"):
        ca = inner[inner["horizon"] == h]
        c = cqr_correction(ca["y"].to_numpy(), ca["lo"].to_numpy(), ca["hi"].to_numpy(), alpha)
        te = te.copy()
        te["lo_c"], te["hi_c"] = te["lo"] - c, te["hi"] + c
        out.append(te)
    return pd.concat(out) if out else test.assign(lo_c=np.nan, hi_c=np.nan)


def slice_metrics(d: pd.DataFrame, task: str) -> pd.DataFrame:
    """One row per stage (plus ``all``) for one run, one split and one horizon.

    ``d`` needs ``y, point, lo_c, hi_c, origin_cycle, eol_cycle``; SOH quantities are
    fractions (reported in %SOH), RUL in cycles. For RUL, rows with ``y <= 0`` are dropped
    (as in ``runner.compute_metrics``).
    """
    if task == "rul":
        d = d[d["y"] > 0]
    d = d.assign(stage=life_stage(d["origin_cycle"], d["eol_cycle"]))
    rows = []
    for stage in ("all", *STAGES):
        g = d if stage == "all" else d[d["stage"] == stage]
        if g.empty:
            continue
        e = g["point"] - g["y"]
        cov = float(((g["y"] >= g["lo_c"]) & (g["y"] <= g["hi_c"])).mean())
        width = g["hi_c"] - g["lo_c"]
        r: dict[str, object] = {"stage": stage, "n": len(g), "coverage": cov}
        if task == "rul":
            r |= {
                "mae": float(e.abs().mean()),
                "bias": float(e.mean()),
                "optimistic_rate": float((e > 0).mean()),
                "width": float(width.mean()),
            }
        else:
            dist = (g["point"] - THETA).clip(lower=0.005)
            r |= {
                "rmse": float(np.sqrt((e**2).mean()) * 100),
                "width": float(width.mean() * 100),
                "useful_share": float((width < USEFUL_FRAC * dist).mean()),
            }
        rows.append(r)
    return pd.DataFrame(rows)
