"""Phase 4 (ADR-0024) coherent field outputs for serving, next to the deployed raw outputs.

Wraps :class:`battery_rul.serve.field.OnnxFieldPredictor` without changing it. ``predict``
returns both views of one upload:

* ``raw``: exactly the deployed model's output (``OnnxFieldPredictor.predict``) plus its SOH
  estimate history (``soh_path``), as served on ``main``;
* ``coherent``: the ADR-0024 post-processing, which was evaluated but **not adopted**:
  - B1: causal EMA of the SOH estimate over every cycle of the upload;
  - B2: forecast anchored at the smoothed estimate (the head's shape kept);
  - B3: RUL from the anchored forecast's 80 % crossing, else the RUL head (never earlier than
    the forecast allows), with the predicted EOL cycle smoothed causally.

Smoothing strengths are the iTransformer's inner-validation choices in ADR-0024 (SOH 0.2,
EOL 0.1 on every protocol).

**V2 (ADR-0025)** is used when the model's meta carries ``coherence`` settings
(``scripts/train_deploy_phase4.py``): causal EMA of the SOH estimate, a forecast anchor that
decays with the horizon (``tau``), the RUL head's predicted EOL cycle smoothed causally (RUL 0
once the smoothed estimate is below 80 %), and coherent intervals re-calibrated with CQR
corrections fitted on the deployed sub-models' inner-validation predictions.

Without ``coherence`` settings (V1, live models): coherent intervals are the raw calibrated
intervals shifted with the point, **not re-calibrated** (the live models' inner-validation
predictions are not stored).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import pandas as pd

from battery_rul.serve import coherence as co
from battery_rul.serve.field import (
    THETA,
    OnnxFieldPredictor,
    interval_index,
    useful,
    window_inputs,
)
from battery_rul.tasks.samples import TaskSpec, build_samples

ALPHA_SOH = 0.2  #: ADR-0024 inner-validation choice for the iTransformer, all protocols
ALPHA_EOL = 0.1


class CoherentFieldPredictor:
    """Raw (deployed) and coherent (ADR-0024) outputs for one upload."""

    def __init__(
        self, base: OnnxFieldPredictor, alpha_soh: float = ALPHA_SOH, alpha_eol: float = ALPHA_EOL
    ) -> None:
        self.base, self.alpha_soh, self.alpha_eol = base, alpha_soh, alpha_eol
        self._raw_q: dict[str, Any] = {}
        self.v2: dict[str, Any] | None = base.meta.get("coherence")
        if self.v2:
            self.alpha_soh = float(self.v2["alpha_soh"])
            self.alpha_eol = float(self.v2["alpha_eol"])

    # -- every-origin predictions ---------------------------------------------------------
    def _all_origins(self, prepared: Any, task: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        """(origin cycles (n,), point (n, H), calibrated [lo, hi] (n, H, 2)) at every origin."""
        b = self.base
        t = b.tasks[task]
        cell = str(prepared.cycles["cell_id"].iloc[0])
        spec = TaskSpec(
            task="soh" if task == "soh" else "forecast",
            lookback=t.lookback,
            horizons=t.horizons if task == "forecast" else (1,),
            feature_set=b.feature_set,  # type: ignore[arg-type]
        )
        eol = pd.DataFrame({"cell_id": [cell], "eol_cycle": [np.nan]})
        ss = build_samples(prepared, (cell,), eol, spec, "all")
        if task == "rul":
            ss = replace(ss, task="rul", horizons=(0,))
        hist, tab = window_inputs(ss)
        sess = t.members[0]
        try:  # Phase 4 graphs have a dynamic batch axis: one call for every origin
            q = np.asarray(sess.run(None, {"hist": hist, "tab": tab})[0], dtype=np.float64)
        except Exception:
            q = np.concatenate(
                [
                    sess.run(None, {"hist": hist[i : i + 1], "tab": tab[i : i + 1]})[0]
                    for i in range(len(hist))
                ]
            ).astype(np.float64)
        self._raw_q[task] = (q, *interval_index(b._levels[task], t.alpha))
        levels = b._levels[task]
        mid = int(np.argmin(np.abs(np.asarray(levels) - 0.5)))
        lo_i, hi_i = interval_index(levels, t.alpha)
        hz = t.horizons if task == "forecast" else ("0",)
        corr = np.array([t.correction[str(h)] for h in hz])
        lo = np.minimum(q[:, :, lo_i] - corr, q[:, :, hi_i] + corr)
        hi = np.maximum(q[:, :, lo_i] - corr, q[:, :, hi_i] + corr)
        origins = ss.meta["origin_cycle"].to_numpy(dtype=np.int64)
        return origins, q[:, :, mid], np.stack([lo, hi], axis=2)

    # -- public ---------------------------------------------------------------------------
    def predict(self, df: pd.DataFrame, path_points: int = 16) -> dict[str, Any]:
        if self.v2:
            return self._predict_v2(df, path_points)
        b = self.base
        raw = b.predict(df)
        raw["soh_path"] = b.soh_path(df, path_points)
        prepared, _, _ = b.prepare(df)

        o_a, x, ab = self._all_origins(prepared, "soh")
        x, a_lo, a_hi = x[:, 0], ab[:, 0, 0], ab[:, 0, 1]
        s = co.ema(x, self.alpha_soh)
        shift = s - x

        o_f, f, fb = self._all_origins(prepared, "forecast")
        o_r, r_head, rb = self._all_origins(prepared, "rul")
        hz = list(b.tasks["forecast"].horizons)
        s_at = dict(zip(o_a.tolist(), s, strict=True))
        keep = np.array([o in s_at for o in o_f])
        o_f, f, fb = o_f[keep], f[keep], fb[keep]
        s_f = np.array([s_at[o] for o in o_f])
        anch, off = co.anchor_forecast(s_f, f, hz)

        # RUL at every origin: crossing of the anchored path, else the head; then EOL smoothing
        f_at = {o: i for i, o in enumerate(o_f.tolist())}
        head = r_head[:, 0]
        r0 = head.copy()
        idx = [i for i, o in enumerate(o_r.tolist()) if o in f_at]
        if idx:
            j = [f_at[int(o_r[i])] for i in idx]
            rr, _ = co.rul_from_forecast(s_f[j], anch[j], hz, head[idx])
            r0[idx] = rr
        r_s = co.smooth_eol(o_r.astype(float), r0, self.alpha_eol)

        last = int(raw["last_cycle"])
        soh_c, lo_c, hi_c = float(s[-1]), float(a_lo[-1] + shift[-1]), float(a_hi[-1] + shift[-1])
        lo_c = max(lo_c, 0.0)
        forecast = []
        for jh, h in enumerate(hz):
            p, lo, hi = (
                float(anch[-1, jh]),
                float(fb[-1, jh, 0] + off[-1, 0]),
                float(fb[-1, jh, 1] + off[-1, 0]),
            )
            forecast.append(
                {
                    "horizon": int(h),
                    "cycle": last + int(h),
                    "soh": p,
                    "lo": max(lo, 0.0),
                    "hi": hi,
                    "useful": useful(lo, hi, p),
                }
            )
        rul_pt = float(r_s[-1])
        d = rul_pt - float(head[-1])
        r_lo = max(float(rb[-1, 0, 0]) + d, 0.0)
        r_hi = max(float(rb[-1, 0, 1]) + d, r_lo)
        rul_pt = float(np.clip(rul_pt, r_lo, r_hi))
        pts = np.unique(np.linspace(0, len(o_a) - 1, max(path_points, 1)).round().astype(int))
        coherent = {
            **{
                k: raw[k]
                for k in (
                    "protocol",
                    "n_cycles",
                    "last_cycle",
                    "coverage",
                    "cleaning",
                    "ood",
                    "heldout",
                    "model",
                )
            },
            "soh_now": {"soh": soh_c, "lo": lo_c, "hi": hi_c, "useful": useful(lo_c, hi_c, soh_c)},
            "forecast": forecast,
            "rul": {
                "cycles": rul_pt,
                "lo": r_lo,
                "hi": r_hi,
                "eol_cycle": last + rul_pt,
                "threshold_soh": THETA,
                "already_below_threshold": bool(soh_c < THETA),
            },
            "soh_path": [
                {
                    "cycle": int(o_a[i]),
                    "soh": float(s[i]),
                    "lo": max(float(a_lo[i] + shift[i]), 0.0),
                    "hi": float(a_hi[i] + shift[i]),
                }
                for i in pts
            ],
            "method": {
                "adr": "ADR-0024 (evaluated, not adopted)",
                "alpha_soh": self.alpha_soh,
                "alpha_eol": self.alpha_eol,
                "intervals": "raw calibrated intervals shifted with the point; not re-calibrated",
            },
        }
        return {"raw": raw, "coherent": coherent}

    def _predict_v2(self, df: pd.DataFrame, path_points: int) -> dict[str, Any]:
        """ADR-0025 V2 (see module docstring)."""
        b, st = self.base, self.v2
        assert st is not None
        raw = b.predict(df)
        raw["soh_path"] = b.soh_path(df, path_points)
        prepared, _, _ = b.prepare(df)
        cq = st["cqr_correction"]

        o_a, x2, _ = self._all_origins(prepared, "soh")
        qa, lo_i, hi_i = self._raw_q["soh"]
        x = x2[:, 0]
        s = co.ema(x, self.alpha_soh)
        c = float(cq["soh"]["0"])
        a_lo = np.maximum(qa[:, 0, lo_i] + (s - x) - c, 0.0)
        a_hi = qa[:, 0, hi_i] + (s - x) + c

        hz = list(b.tasks["forecast"].horizons)
        _, f, _ = self._all_origins(prepared, "forecast")
        qf, flo, fhi = self._raw_q["forecast"]
        tau = float("inf") if st.get("tau") is None else float(st["tau"])
        anch, offs = co.anchor_forecast_decay(s[-1:], f[-1:], hz, tau)
        last = int(raw["last_cycle"])
        forecast = []
        for j, h in enumerate(hz):
            cj = float(cq["forecast"][str(h)])
            p = float(anch[0, j])
            lo = float(qf[-1, j, flo] + offs[0, j] - cj)
            hi = float(qf[-1, j, fhi] + offs[0, j] + cj)
            forecast.append(
                {
                    "horizon": int(h),
                    "cycle": last + int(h),
                    "soh": p,
                    "lo": max(lo, 0.0),
                    "hi": hi,
                    "useful": useful(lo, hi, p),
                }
            )

        o_r, r_head, _ = self._all_origins(prepared, "rul")
        qr, rlo, rhi = self._raw_q["rul"]
        head = r_head[:, 0]
        r_s = co.smooth_eol(o_r.astype(float), head, self.alpha_eol)
        s_last = float(s[-1])
        rul_pt = 0.0 if s_last < THETA else float(r_s[-1])
        d = rul_pt - float(head[-1])
        cr = float(cq["rul"]["0"])
        r_lo = max(float(qr[-1, 0, rlo]) + d - cr, 0.0)
        r_hi = max(float(qr[-1, 0, rhi]) + d + cr, r_lo)
        rul_pt = float(np.clip(rul_pt, r_lo, r_hi))

        pts = np.unique(np.linspace(0, len(o_a) - 1, max(path_points, 1)).round().astype(int))
        lo_now, hi_now = float(a_lo[-1]), float(a_hi[-1])
        keep = (
            "protocol",
            "n_cycles",
            "last_cycle",
            "coverage",
            "cleaning",
            "ood",
            "heldout",
            "model",
        )
        coherent = {
            **{k: raw[k] for k in keep},
            "soh_now": {
                "soh": s_last,
                "lo": lo_now,
                "hi": hi_now,
                "useful": useful(lo_now, hi_now, s_last),
            },
            "forecast": forecast,
            "rul": {
                "cycles": rul_pt,
                "lo": r_lo,
                "hi": r_hi,
                "eol_cycle": last + rul_pt,
                "threshold_soh": THETA,
                "already_below_threshold": bool(s_last < THETA),
            },
            "soh_path": [
                {
                    "cycle": int(o_a[i]),
                    "soh": float(s[i]),
                    "lo": float(a_lo[i]),
                    "hi": float(a_hi[i]),
                }
                for i in pts
            ],
            "method": {
                "adr": "ADR-0025 V2",
                "alpha_soh": self.alpha_soh,
                "tau": st.get("tau"),
                "alpha_eol": self.alpha_eol,
                "intervals": "CQR re-calibrated on inner validation",
            },
        }
        return {"raw": raw, "coherent": coherent}
