"""ADR-0024 coherence post-processing: causality and exactness on synthetic sequences."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from battery_rul.serve.coherence import (
    anchor_forecast,
    choose_alpha,
    ema,
    ema_by_group,
    jitter,
    rul_from_forecast,
    smooth_eol,
)


def test_ema_is_causal_and_exact() -> None:
    x = np.array([1.0, 0.0, 0.0, 1.0])
    np.testing.assert_allclose(ema(x, 0.5), [1.0, 0.5, 0.25, 0.625])
    np.testing.assert_allclose(ema(x, 1.0), x)
    y = x.copy()
    y[3] = 100.0  # perturb the future: the past must not change
    np.testing.assert_allclose(ema(y, 0.3)[:3], ema(x, 0.3)[:3])
    with pytest.raises(ValueError):
        ema(x, 0.0)


def test_ema_by_group_respects_order_and_groups() -> None:
    df = pd.DataFrame(
        {"cell": ["a", "a", "b", "a"], "origin_cycle": [3, 1, 1, 2], "v": [3.0, 1.0, 9.0, 2.0]}
    )
    s = ema_by_group(df, "v", 0.5, ["cell"])
    assert s[1] == 1.0 and s[3] == 1.5 and s[0] == 2.25 and s[2] == 9.0


def test_anchor_starts_at_estimate_and_keeps_shape() -> None:
    hz = [1, 10, 50]
    f = np.array([[0.90, 0.88, 0.80], [0.95, 0.95, 0.95]])
    s = np.array([0.93, 0.95])
    a, off = anchor_forecast(s, f, hz)
    g = (f[:, 1] - f[:, 0]) / 9
    np.testing.assert_allclose(a[:, 0], s + g * 1)
    np.testing.assert_allclose(np.diff(a, axis=1), np.diff(f, axis=1))  # shape kept
    np.testing.assert_allclose(a, f + off)


def test_rul_crossing_exact_on_linear_path() -> None:
    hz = [10, 20, 40]
    s = np.array([0.90, 0.85, 0.79])
    slope = -0.001  # per cycle
    a = s[:, None] + slope * np.array(hz)[None, :]
    rul, crossed = rul_from_forecast(s, a, hz, rul_head=np.array([500.0, 500.0, 500.0]))
    assert crossed.tolist() == [False, False, True]
    # 0.90 never reaches 0.80 within 40 cycles -> head (500); 0.85 crosses at 50 > 40 -> head;
    # 0.79 is already below -> 0
    np.testing.assert_allclose(rul, [500.0, 500.0, 0.0])
    s2 = np.array([0.82])
    a2 = s2[:, None] + slope * np.array(hz)[None, :]
    r2, c2 = rul_from_forecast(s2, a2, hz, rul_head=np.array([5.0]))
    assert c2[0] and r2[0] == pytest.approx(20.0)
    r3, c3 = rul_from_forecast(np.array([0.95]), np.full((1, 3), 0.95), hz, np.array([12.0]))
    assert not c3[0] and r3[0] == 40.0  # never earlier than the forecast horizon allows


def test_smooth_eol_constant_input_is_unchanged() -> None:
    origin = np.arange(100, 140, dtype=float)
    rul = 500.0 - origin  # EOL constant at 500
    np.testing.assert_allclose(smooth_eol(origin, rul, 0.2), rul)


def test_choose_alpha_and_jitter() -> None:
    best, scores = choose_alpha(lambda a: (a - 0.3) ** 2)
    assert best == 0.3 and len(scores) == 5
    assert choose_alpha(lambda a: 1.0)[0] == 1.0  # ties -> least smoothing
    o = np.array([1, 2, 3, 5, 6])
    t = np.array([10.0, 9.0, 8.0, 6.0, 5.0])
    assert jitter(o, t, t) == 0.0
    assert jitter(o, t + np.array([0, 1, 0, 0, 1]), t) == pytest.approx(1.0)


def test_require_inner_rejects_test_rows() -> None:
    from battery_rul.serve.coherence import require_inner

    ok = pd.DataFrame({"inner_fold": [0, 1], "y": [1.0, 0.9]})
    assert require_inner(ok) is ok
    with pytest.raises(ValueError, match="inner_fold"):
        require_inner(pd.DataFrame({"split": ["test1"], "y": [1.0]}))
    with pytest.raises(ValueError, match="test-split"):
        require_inner(pd.DataFrame({"inner_fold": [0], "split": ["test1"]}))


def test_decaying_anchor() -> None:
    from battery_rul.serve.coherence import anchor_forecast_decay

    hz = [1, 10, 50, 100]
    f = np.array([[0.90, 0.89, 0.85, 0.80]])
    s = np.array([0.95])
    full, _ = anchor_forecast(s, f, hz)
    a_inf, _ = anchor_forecast_decay(s, f, hz, float("inf"))
    np.testing.assert_allclose(a_inf, full)
    a, off = anchor_forecast_decay(s, f, hz, 10.0)
    np.testing.assert_allclose(a[:, 0], full[:, 0])  # same start
    assert abs(a[0, -1] - f[0, -1]) < 1e-3  # returns to the head at long horizons
    assert np.all(np.diff(np.abs(off[0])) <= 0)
