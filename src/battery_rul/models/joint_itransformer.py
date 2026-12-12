"""Joint field iTransformer (ADR-0027): one network for SOH now, forecast and RUL.

The shared iTransformer encoder (:class:`ITransformer`, field mode: variate tokens, mean
readout) feeds one output layer with ``1 + H + 1`` columns of quantiles:

* column 0: SOH now, learned as ``SOH - mean training SOH``;
* columns 1..H: ``Delta_h = SOH(k+h) - SOH_k``; the reported forecast is
  ``SOH_now_median + Delta_h``, so it starts from the estimate by construction;
* column H+1: RUL, learned as ``RUL / median training RUL``.

Loss: mean pinball loss of each part (equal weights) + ``consistency`` times a penalty on the
medians that ties RUL to the forecast's 80 % crossing and to SOH now (ADR-0027).

Samples come from :func:`joint_samples`, which aligns the three field task SampleSets (built
with the same lookback, so the windows are identical) on (cell, origin).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import torch

from battery_rul.models.base import FitInfo, Prediction, SampleSet
from battery_rul.models.itransformer import ITransformer
from battery_rul.models.neural import masked_pinball

THETA = 0.8
RUL_COL = -1  #: horizon code of the RUL column in a joint SampleSet


def _keys(s: SampleSet) -> list[tuple[str, int]]:
    return list(zip(s.meta["cell_id"].astype(str), s.meta["origin_cycle"].astype(int), strict=True))


def joint_samples(soh: SampleSet, fc: SampleSet, rul: SampleSet) -> SampleSet:
    """Align three field SampleSets (same lookback) on the forecast rows.

    ``y`` columns: [SOH_k, SOH_(k+h) for each horizon, RUL_k]; masks follow each task (RUL
    is masked after EOL, where it has no RUL sample). Inputs are the forecast windows, which
    equal the SOH and RUL windows in the field setting (checked).
    """
    ia = {k: i for i, k in enumerate(_keys(soh))}
    ir = {k: i for i, k in enumerate(_keys(rul))}
    n, h = len(fc), fc.y.shape[1]
    y = np.zeros((n, h + 2), dtype=np.float32)
    m = np.zeros((n, h + 2), dtype=bool)
    y[:, 1 : h + 1], m[:, 1 : h + 1] = fc.y, fc.y_mask
    for j, k in enumerate(_keys(fc)):
        if (i := ia.get(k)) is not None:
            if not np.array_equal(soh.x_hist[i], fc.x_hist[j], equal_nan=True):
                raise ValueError("SOH and forecast windows differ: build them with one lookback")
            y[j, 0], m[j, 0] = soh.y[i, 0], soh.y_mask[i, 0]
        if (i := ir.get(k)) is not None:
            y[j, -1], m[j, -1] = rul.y[i, 0], rul.y_mask[i, 0]
    return SampleSet(
        task="forecast",
        x_hist=fc.x_hist,
        hist_mask=fc.hist_mask,
        x_tab=fc.x_tab,
        y=y,
        y_mask=m,
        horizons=(0, *fc.horizons, RUL_COL),
        channel_names=fc.channel_names,
        feature_names=fc.feature_names,
        meta=fc.meta,
    )


def task_view(j: SampleSet, task: str) -> SampleSet:
    """The joint samples seen as one task's SampleSet (same rows), for prediction frames."""
    h = len(j.horizons) - 2
    cols = {"soh": slice(0, 1), "forecast": slice(1, h + 1), "rul": slice(h + 1, h + 2)}[task]
    hz = (0,) if task != "forecast" else tuple(j.horizons[1 : h + 1])
    return replace(j, task=task, y=j.y[:, cols], y_mask=j.y_mask[:, cols], horizons=hz)  # type: ignore[arg-type]


def split_prediction(p: Prediction, n_h: int) -> dict[str, Prediction]:
    """Joint (n, 1+H+1) prediction -> per-task Predictions."""
    out = {}
    for task, cols in (
        ("soh", slice(0, 1)),
        ("forecast", slice(1, n_h + 1)),
        ("rul", slice(n_h + 1, n_h + 2)),
    ):
        q = p.quantiles[:, cols] if p.quantiles is not None else None
        out[task] = Prediction(
            point=p.point[:, cols], quantiles=q, quantile_levels=p.quantile_levels
        )
    return out


class JointITransformer(ITransformer):
    """One iTransformer for the three field tasks (ADR-0027)."""

    name = "joint_itransformer"

    def __init__(self, *, consistency: float = 0.0, **kwargs: Any) -> None:
        self.consistency = float(consistency)
        super().__init__(**kwargs)

    # ---- targets ---------------------------------------------------------------------
    def fit(self, train: SampleSet, val: SampleSet | None = None) -> FitInfo:
        if train.horizons[0] != 0 or train.horizons[-1] != RUL_COL:
            raise ValueError("JointITransformer needs joint_samples() input")
        self._jh = len(train.horizons) - 2
        self._jhz = np.asarray(train.horizons[1:-1], dtype=np.float64)
        y, m = train.y.astype(np.float64), train.y_mask
        self._jmu = float(np.mean(y[m[:, 0], 0])) if m[:, 0].any() else 0.0
        self._jscale = float(np.median(y[m[:, -1], -1])) if m[:, -1].any() else 1.0
        self._jscale = self._jscale or 1.0
        return super().fit(
            self._delta_mask(train), self._delta_mask(val) if val is not None else None
        )

    def _delta_mask(self, s: SampleSet) -> SampleSet:
        """A Delta target needs both SOH(k+h) and SOH_k."""
        m = s.y_mask.copy()
        m[:, 1 : self._jh + 1] &= m[:, [0]]
        return replace(s, y_mask=m)

    def _y_to_target(self, s: SampleSet) -> np.ndarray:
        y = s.y.astype(np.float64)
        t = np.empty_like(y)
        t[:, 0] = y[:, 0] - self._jmu
        t[:, 1 : self._jh + 1] = y[:, 1 : self._jh + 1] - y[:, [0]]
        t[:, -1] = y[:, -1] / self._jscale
        return t

    def _target_to_y(self, s: SampleSet, t: np.ndarray) -> np.ndarray:
        assert self.quantiles is not None
        mid = self.quantiles.index(0.5)
        out = np.empty_like(t)
        out[:, 0] = t[:, 0] + self._jmu
        # the reported SOH is the median after quantile rearrangement (NeuralModel.predict)
        soh_med = np.sort(t[:, 0], axis=-1)[:, mid] + self._jmu
        out[:, 1 : self._jh + 1] = soh_med[:, None, None] + t[:, 1 : self._jh + 1]
        out[:, -1] = np.maximum(t[:, -1] * self._jscale, 0.0)
        return out

    # ---- loss ------------------------------------------------------------------------
    def _loss(self, pred: torch.Tensor, y: torch.Tensor, m: torch.Tensor) -> torch.Tensor:
        assert self.quantiles is not None
        q = torch.tensor(self.quantiles, dtype=pred.dtype, device=pred.device)
        h = self._jh
        parts = [
            masked_pinball(pred[:, :1], y[:, :1], m[:, :1], q),
            masked_pinball(pred[:, 1 : h + 1], y[:, 1 : h + 1], m[:, 1 : h + 1], q),
            masked_pinball(pred[:, h + 1 :], y[:, h + 1 :], m[:, h + 1 :], q),
        ]
        loss = (parts[0] + parts[1] + parts[2]) / 3.0
        # ADR-0028: the penalty is a training regulariser; validation (early stopping, pruning)
        # scores the pinball loss only, so trials with different lambda are comparable
        if self.consistency > 0 and self.module is not None and self.module.training:
            loss = loss + self.consistency * self._penalty(pred)
        return loss

    def _penalty(self, pred: torch.Tensor) -> torch.Tensor:
        """ADR-0027 consistency on the medians (units: cycles / median training RUL)."""
        assert self.quantiles is not None
        mid = self.quantiles.index(0.5)
        h = self._jh
        soh = pred[:, 0, mid] + self._jmu
        fc = soh[:, None] + pred[:, 1 : h + 1, mid]
        rul = pred[:, -1, mid]  # scaled cycles
        hz = torch.tensor(self._jhz / self._jscale, dtype=pred.dtype, device=pred.device)
        below = (fc < THETA).detach().to(pred.dtype)
        p1 = torch.relu(rul[:, None] - hz[None, :]) * below
        p2 = torch.relu(hz[None, :] - rul[:, None]) * (1.0 - below)
        p3 = torch.relu(rul) * (soh < THETA).detach().to(pred.dtype)
        return p1.mean() + p2.mean() + p3.mean()

    def predict_tasks(self, samples: SampleSet) -> dict[str, Prediction]:
        return split_prediction(self.predict(samples), self._jh)
