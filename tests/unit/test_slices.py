"""Life-stage slice metrics (eval/slices.py)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from battery_rul.eval.slices import calibrate_cqr, life_stage, slice_metrics, usable


def test_life_stage_bins_and_censoring() -> None:
    origin = pd.Series([0, 29, 30, 69, 70, 100, 120, 10])
    eol = pd.Series([100, 100, 100, 100, 100, 100, 100, np.nan])
    s = life_stage(origin, eol)
    assert s.iloc[:7].tolist() == ["early", "early", "mid", "mid", "late", "late", "late"]
    assert pd.isna(s.iloc[7])


def _frame(task: str) -> pd.DataFrame:
    rng = np.random.default_rng(0)
    n = 300
    origin = rng.integers(0, 100, n)
    y = (1.0 - origin / 400) if task != "rul" else (100.0 - origin).astype(float)
    point = y + rng.normal(0, 0.01 if task != "rul" else 5, n)
    return pd.DataFrame(
        {
            "horizon": 50 if task != "rul" else 0,
            "y": y,
            "mask": True,
            "point": point,
            "lo": point - (0.02 if task != "rul" else 10),
            "hi": point + (0.02 if task != "rul" else 10),
            "origin_cycle": origin,
            "eol_cycle": 100.0,
        }
    )


def test_soh_slices_match_pooled_and_units() -> None:
    d = _frame("forecast")
    d["lo_c"], d["hi_c"] = d["lo"], d["hi"]
    t = slice_metrics(d, "forecast").set_index("stage")
    rmse_all = np.sqrt(((d.point - d.y) ** 2).mean()) * 100
    assert t.loc["all", "rmse"] == pytest.approx(rmse_all)
    assert t.loc["all", "width"] == pytest.approx(4.0)  # %SOH
    assert t.loc[["early", "mid", "late"], "n"].sum() == len(d)
    # pooled RMSE^2 is the n-weighted mean of the stage RMSE^2
    parts = t.loc[["early", "mid", "late"]]
    assert np.sqrt((parts.rmse**2 * parts.n).sum() / parts.n.sum()) == pytest.approx(rmse_all)


def test_rul_optimistic_rate_sign() -> None:
    d = _frame("rul")
    d["point"] = d["y"] + 7.0  # always late = optimistic
    d["lo_c"], d["hi_c"] = d["point"] - 1, d["point"] + 1
    t = slice_metrics(d, "rul").set_index("stage")
    assert (t["optimistic_rate"] == 1.0).all() and np.allclose(t["bias"], 7.0)
    assert (t["coverage"] == 0.0).all()


def test_calibrate_cqr_reaches_nominal_coverage_on_exchangeable_data() -> None:
    inner, test = _frame("forecast"), _frame("forecast")
    rng = np.random.default_rng(1)
    for d in (inner, test):  # model intervals too narrow: raw coverage well below 90 %
        d["y"] = d["point"] + rng.normal(0, 0.05, len(d))
    out = calibrate_cqr(usable(inner), usable(test), alpha=0.1)
    cov = ((out.y >= out.lo_c) & (out.y <= out.hi_c)).mean()
    assert 0.85 <= cov <= 0.95
