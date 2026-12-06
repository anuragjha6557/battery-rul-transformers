"""Coherent, smooth field outputs (ADR-0024): one consistent story from three heads.

The field model has three independently trained heads: SOH now (F-A), forecast (F-B) and RUL
(F-C). This module post-processes their outputs so they agree, without any state-space model
(owner decision: no Kalman filter):

* **B1** causal EMA of the per-cycle SOH estimate (:func:`ema`);
* **B2** forecast anchored at the smoothed estimate, keeping the head's own shape
  (:func:`anchor_forecast`);
* **B3** RUL read from the anchored forecast's 80 % crossing, else the RUL head (never earlier
  than the forecast allows), with the predicted EOL cycle smoothed causally
  (:func:`rul_from_forecast`, :func:`smooth_eol`).

Everything is causal: a value at origin ``k`` depends only on origins ``<= k``. Smoothing
strengths are chosen on inner-validation predictions only (:func:`choose_alpha`).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import numpy as np
import pandas as pd

ALPHAS: tuple[float, ...] = (1.0, 0.5, 0.3, 0.2, 0.1)
THETA = 0.8


def ema(x: np.ndarray, alpha: float) -> np.ndarray:
    """Causal exponential moving average; ``s[0] = x[0]``. NaNs carry the previous value."""
    if not 0.0 < alpha <= 1.0:
        raise ValueError("alpha must be in (0, 1]")
    x = np.asarray(x, dtype=np.float64)
    out = np.empty_like(x)
    prev = np.nan
    for i, v in enumerate(x):
        if np.isnan(prev):
            prev = v
        elif not np.isnan(v):
            prev = alpha * v + (1.0 - alpha) * prev
        out[i] = prev
    return out


def ema_by_group(
    df: pd.DataFrame, col: str, alpha: float, group: Sequence[str], order: str = "origin_cycle"
) -> pd.Series:
    """EMA of ``df[col]`` within each group, in ``order``; returned aligned to ``df.index``."""
    out = pd.Series(np.nan, index=df.index, dtype=np.float64)
    for _, g in df.groupby(list(group), sort=False):
        g = g.sort_values(order)
        out.loc[g.index] = ema(g[col].to_numpy(), alpha)
    return out


def choose_alpha(
    score: Callable[[float], float], grid: Sequence[float] = ALPHAS
) -> tuple[float, dict[float, float]]:
    """The grid value with the lowest ``score(alpha)`` (ties: the larger alpha, less smoothing)."""
    scores = {a: float(score(a)) for a in grid}
    best = min(grid, key=lambda a: (scores[a], -a))
    return best, scores


def anchor_forecast(
    s_now: np.ndarray, forecast: np.ndarray, horizons: Sequence[int]
) -> tuple[np.ndarray, np.ndarray]:
    """Anchor a (n, H) forecast at the smoothed estimate ``s_now`` (n,).

    ``A(h) = s + (F(h) - F(h1)) + g * h1`` with ``g = (F(h2) - F(h1)) / (h2 - h1)``: the head's
    shape is kept, its first step starts at the estimate. Returns (anchored, offset (n, 1)),
    where the offset also shifts the forecast's quantiles.
    """
    f = np.asarray(forecast, dtype=np.float64)
    h = np.asarray(horizons, dtype=np.float64)
    if f.ndim != 2 or f.shape[1] != len(h) or len(h) < 2:
        raise ValueError("forecast must be (n, H) with at least two horizons")
    g = (f[:, 1] - f[:, 0]) / (h[1] - h[0])
    offset = (np.asarray(s_now, dtype=np.float64) - f[:, 0] + g * h[0])[:, None]
    return f + offset, offset


def rul_from_forecast(
    s_now: np.ndarray,
    anchored: np.ndarray,
    horizons: Sequence[int],
    rul_head: np.ndarray,
    theta: float = THETA,
) -> tuple[np.ndarray, np.ndarray]:
    """Cycles until the anchored median path ``(0, s), (h, A(h))`` first crosses ``theta``.

    No crossing within the largest horizon ``H``: ``max(rul_head, H)``. ``s < theta``: 0.
    Returns (rul, crossed) where ``crossed`` marks rows answered by the forecast.
    """
    s = np.asarray(s_now, dtype=np.float64)
    a = np.asarray(anchored, dtype=np.float64)
    hz = np.concatenate([[0.0], np.asarray(horizons, dtype=np.float64)])
    path = np.column_stack([s, a])
    rul = np.empty(len(s))
    crossed = np.zeros(len(s), dtype=bool)
    for i in range(len(s)):
        p = path[i]
        if p[0] < theta:
            rul[i], crossed[i] = 0.0, True
            continue
        below = np.nonzero(p < theta)[0]
        if below.size == 0:
            rul[i] = max(float(rul_head[i]), hz[-1])
            continue
        j = int(below[0])
        x0, x1, y0, y1 = hz[j - 1], hz[j], p[j - 1], p[j]
        rul[i] = x0 + (y0 - theta) / (y0 - y1) * (x1 - x0)
        crossed[i] = True
    return rul, crossed


def smooth_eol(origin: np.ndarray, rul: np.ndarray, alpha: float) -> np.ndarray:
    """Causal EMA of the predicted EOL cycle ``origin + rul`` (one cell, origins ascending);
    returns the smoothed RUL ``max(eol~ - origin, 0)``."""
    o = np.asarray(origin, dtype=np.float64)
    eol = ema(o + np.asarray(rul, dtype=np.float64), alpha)
    return np.maximum(eol - o, 0.0)


def jitter(origin: np.ndarray, pred: np.ndarray, truth: np.ndarray) -> float:
    """Mean |dPred - dTruth| over consecutive origins (step of exactly one cycle)."""
    o = np.asarray(origin, dtype=np.float64)
    keep = np.diff(o) == 1
    if not keep.any():
        return float("nan")
    dp = np.diff(np.asarray(pred, dtype=np.float64))[keep]
    dt = np.diff(np.asarray(truth, dtype=np.float64))[keep]
    return float(np.mean(np.abs(dp - dt)))


def require_inner(df: pd.DataFrame) -> pd.DataFrame:
    """Leakage guard: smoothing strengths and conformal corrections may only be fitted on
    cross-fit inner-validation predictions (``inner_fold`` column, no test ``split``)."""
    if "inner_fold" not in df.columns:
        raise ValueError("choices must be fitted on inner-validation predictions (no inner_fold)")
    if "split" in df.columns and not df["split"].isin(["inner"]).all():
        raise ValueError("test-split rows passed where only inner-validation rows are allowed")
    return df


TAUS: tuple[float, ...] = (10.0, 25.0, 50.0, 100.0, float("inf"))


def anchor_forecast_decay(
    s_now: np.ndarray, forecast: np.ndarray, horizons: Sequence[int], tau: float
) -> tuple[np.ndarray, np.ndarray]:
    """ADR-0025 B2': the anchoring offset decays with the horizon.

    ``A(h) = F(h) + o * exp(-(h - h1) / tau)`` with ADR-0024's offset ``o``; ``tau = inf`` is
    full anchoring (:func:`anchor_forecast`). Returns (anchored (n, H), offsets (n, H)).
    """
    _, off = anchor_forecast(s_now, forecast, horizons)
    h = np.asarray(horizons, dtype=np.float64)
    w = np.ones_like(h) if np.isinf(tau) else np.exp(-(h - h[0]) / tau)
    offs = off * w[None, :]
    return np.asarray(forecast, dtype=np.float64) + offs, offs
