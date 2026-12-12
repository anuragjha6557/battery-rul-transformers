"""ADR-0027 joint field model: alignment, coherence by construction, causality, penalty."""

from __future__ import annotations

import numpy as np
import pytest
import torch
from test_leakage import EOL, TEST, TRAIN, _field_cycles

from battery_rul.models.joint_itransformer import (
    JointITransformer,
    joint_samples,
    split_prediction,
    task_view,
)
from battery_rul.tasks.samples import TaskSpec, build_samples, prepare_cycles

FS, L, HZ = "field_rel", 8, (1, 5)
TINY = {
    "d_model": 16,
    "n_heads": 2,
    "n_layers": 1,
    "channels": "all",
    "max_epochs": 3,
    "patience": 2,
    "device": "cpu",
    "batch_size": 64,
}


def _joint(cycles, cells):  # type: ignore[no-untyped-def]
    prep = prepare_cycles(cycles, TRAIN, FS)
    ss = {
        t: build_samples(
            prep, cells, EOL, TaskSpec(task=t, lookback=L, horizons=HZ, feature_set=FS)
        )
        for t in ("soh", "forecast", "rul")
    }
    return joint_samples(ss["soh"], ss["forecast"], ss["rul"]), ss


def test_alignment_matches_each_task() -> None:
    j, ss = _joint(_field_cycles(), TRAIN)
    assert j.y.shape[1] == 1 + len(HZ) + 1 and j.horizons == (0, *HZ, -1)
    np.testing.assert_array_equal(task_view(j, "forecast").y, ss["forecast"].y)
    k = {
        (c, o): i
        for i, (c, o) in enumerate(
            zip(ss["rul"].meta.cell_id, ss["rul"].meta.origin_cycle, strict=True)
        )
    }
    for row, (c, o) in enumerate(zip(j.meta.cell_id, j.meta.origin_cycle, strict=True)):
        if (c, o) in k:
            assert j.y_mask[row, -1] and j.y[row, -1] == ss["rul"].y[k[(c, o)], 0]
        else:
            assert not j.y_mask[row, -1]  # after EOL: no RUL target


def test_forecast_starts_from_the_estimate() -> None:
    j, _ = _joint(_field_cycles(), TRAIN)
    m = JointITransformer(consistency=0.1, **TINY)
    m.fit(j, None)
    p = split_prediction(m.predict(j), len(HZ))
    # reported forecast - reported SOH = the model's own Delta median (exact, by construction)
    m.module.eval()
    xh, xt = m._x(j)
    with torch.no_grad():
        t = m.module(xh, xt).numpy().astype(np.float64)
    delta_med = np.sort(t[:, 1 : len(HZ) + 1], axis=-1)[..., m.quantiles.index(0.5)]
    np.testing.assert_allclose(p["forecast"].point - p["soh"].point, delta_med, atol=1e-6)
    assert p["rul"].point.min() >= 0.0


def test_no_future_inputs() -> None:
    m = JointITransformer(**TINY)
    j, _ = _joint(_field_cycles(), TRAIN)
    m.fit(j, None)
    clean, _ = _joint(_field_cycles(), TEST)
    bad_c = _field_cycles()
    k = 20
    fut = (bad_c["cell_id"] == TEST[0]) & (bad_c["cycle_idx"] > k)
    num = bad_c.select_dtypes("number").columns.drop("cycle_idx")
    bad_c.loc[fut, num] = bad_c.loc[fut, num] * -7.0 + 3.0
    bad, _ = _joint(bad_c, TEST)
    a, b = m.predict(clean), m.predict(bad)
    sa = (clean.meta.origin_cycle <= k).to_numpy()
    sb = (bad.meta.origin_cycle <= k).to_numpy()
    np.testing.assert_allclose(a.point[sa][:, 0], b.point[sb][:, 0], atol=1e-6)  # SOH now


def test_penalty_zero_when_consistent() -> None:
    m = JointITransformer(consistency=1.0, **TINY)
    m._jh, m._jhz, m._jmu, m._jscale = 2, np.array([10.0, 50.0]), 0.0, 100.0
    q = len(m.quantiles)
    ok = torch.zeros(1, 4, q)
    ok[0, 0], ok[0, 1:3], ok[0, 3] = 0.95, 0.0, 0.6  # SOH 95 %, flat forecast, RUL 60 >= 50
    assert float(m._penalty(ok)) == pytest.approx(0.0)
    bad = ok.clone()
    bad[0, 0] = 0.7  # SOH below 80 % but RUL > 0
    assert float(m._penalty(bad)) > 0.0
