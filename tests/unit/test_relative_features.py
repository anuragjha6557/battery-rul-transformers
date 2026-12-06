"""ADR-0025 cell-relative field features: exact definition and causality."""

from __future__ import annotations

import numpy as np
import pandas as pd

from battery_rul.tasks.samples import REL_BASELINE_N, is_relative, relativize


def _df() -> pd.DataFrame:
    rng = np.random.default_rng(0)
    rows = []
    for cell, off in (("A", 0.0), ("B", 5.0)):
        for j in range(30):
            rows.append(
                {
                    "cell_id": cell,
                    "cycle_idx": j + 1,
                    "x": off + j + rng.normal(0, 0.1),
                    "cycle_count": np.log1p(j + 1),
                }
            )
    return pd.DataFrame(rows)


def test_definition_and_exclusions() -> None:
    df = _df()
    out = relativize(df, ("x", "cycle_count"))
    for _, g in df.groupby("cell_id"):
        o = out.loc[g.index, "x"].to_numpy()
        x = g["x"].to_numpy()
        assert o[0] == 0.0  # first row minus its own median
        for j in (3, 9, 20):
            base = np.median(x[: min(j + 1, REL_BASELINE_N)])
            assert o[j] == np.float64(x[j] - base)
    pd.testing.assert_series_equal(out["cycle_count"], df["cycle_count"])  # excluded


def test_relative_removes_cell_offsets() -> None:
    out = relativize(_df(), ("x",))
    a, b = (out[out.cell_id == c]["x"].to_numpy() for c in ("A", "B"))
    assert abs(a.mean() - b.mean()) < 0.2  # offset of 5 removed


def test_causal_future_perturbation() -> None:
    df = _df()
    k = 6
    bad = df.copy()
    fut = bad.cycle_idx > k
    bad.loc[fut, "x"] = bad.loc[fut, "x"] * -9 + 100
    a, b = relativize(df, ("x",)), relativize(bad, ("x",))
    np.testing.assert_array_equal(a.loc[~fut, "x"], b.loc[~fut, "x"])


def test_flags() -> None:
    assert is_relative("field_rel") and is_relative("field_curve_rel")
    assert not is_relative("field") and not is_relative("field_curve")


def test_sparse_channel_uses_first_valid_values() -> None:
    df = _df()
    df.loc[df.cycle_idx <= 12, "x"] = np.nan  # first valid value at cycle 13
    out = relativize(df, ("x",))
    for _, g in df.groupby("cell_id"):
        o, x = out.loc[g.index, "x"].to_numpy(), g["x"].to_numpy()
        assert np.isnan(o[:12]).all() and o[12] == 0.0
        assert o[-1] == np.float64(x[-1] - np.median(x[12:22]))
