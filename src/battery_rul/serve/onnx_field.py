"""ONNX export of the field models (ADR-0022): one graph per task averaging all members.

    inputs:  hist (1, L, C+1) float32  scaled channels (NaN/missing -> 0) + validity mask as the
                                       last channel, oldest row first, left-padded with zeros
             tab  (1, 1)      float32  raw log1p(last cycle_idx)
    output:  q    (1, H, Q)    float32 quantiles (SOH fraction or cycles), mean over members of
                                       the member quantiles sorted along Q

Inside the graph, per member: tab standardised with the member's tab_mu/tab_sd, the member module,
target -> output units (soh/forecast: + member y_offset per horizon; rul: x member rul_scale,
clipped at 0), sort along Q (rearrangement); then the mean over members.

torch is imported inside the functions (OpenMP isolation, CLAUDE.md): serving with
:class:`battery_rul.serve.field.OnnxFieldPredictor` never imports this module's torch path.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from battery_rul.data import cleaning as cl
from battery_rul.data.quality import LONG_REST_S
from battery_rul.serve import field as sf
from battery_rul.tasks.samples import CLIP_Z, SKIPPED_CV_S

if TYPE_CHECKING:
    from battery_rul.serve.field import FieldPredictor

OPSET = 17


def field_wrapper(members: list[Any], task: str) -> Any:
    """``nn.Module``: mean over all members of the sorted member quantiles."""
    import torch
    from torch import nn

    class _Member(nn.Module):
        mu: torch.Tensor
        sd: torch.Tensor
        off: torch.Tensor

        def __init__(self, m: Any) -> None:
            super().__init__()
            self.module = m.module.eval()
            mu = np.atleast_1d(np.asarray(m._tab_mu, dtype=np.float64))
            sd = np.atleast_1d(np.asarray(m._tab_sd, dtype=np.float64))
            self.register_buffer("mu", torch.tensor(mu, dtype=torch.float32))
            self.register_buffer("sd", torch.tensor(sd, dtype=torch.float32))
            self.register_buffer(
                "off", torch.tensor(np.asarray(m._y_offset), dtype=torch.float32)[None, :, None]
            )
            self.rul_scale = float(m._rul_scale)

        def forward(self, hist: torch.Tensor, tab: torch.Tensor) -> torch.Tensor:
            t = self.module(hist, (tab - self.mu) / self.sd)
            y = torch.clamp(t * self.rul_scale, min=0.0) if task == "rul" else t + self.off
            return torch.sort(y, dim=2)[0]

    class FieldWrapper(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.members = nn.ModuleList([_Member(m) for m in members])

        def forward(self, hist: torch.Tensor, tab: torch.Tensor) -> torch.Tensor:
            return torch.stack([m(hist, tab) for m in self.members]).mean(dim=0)

    return FieldWrapper().eval()


def export_task(fp: FieldPredictor, task: str, out: Path) -> Path:
    """Write ``<out>/<task>.onnx`` for the torch predictor ``fp``; returns the path."""
    import torch

    t = fp.tasks[task]
    w = field_wrapper(t.members, task)
    hist = torch.zeros(1, t.lookback, len(fp.channels) + 1)
    hist[:, :, -1] = 1.0
    path = out / f"{task}.onnx"
    torch.onnx.export(
        w,
        (hist, torch.zeros(1, 1)),
        str(path),
        input_names=["hist", "tab"],
        output_names=["q"],
        opset_version=OPSET,
        dynamo=False,
    )
    return path


def cleaning_constants() -> dict[str, Any]:
    return {
        "physical_ranges": {k: list(v) for k, v in cl.PHYSICAL_RANGES.items()},
        "robust_cols": list(cl.ROBUST_COLS),
        "robust_window": cl.ROBUST_WINDOW,
        "robust_k": cl.ROBUST_K,
        "robust_min_history": cl.ROBUST_MIN_HISTORY,
        "robust_rel_floor": cl.ROBUST_REL_FLOOR,
        "pause_factor": cl.PAUSE_FACTOR,
        "pause_min_history": 3,  # expanding(min_periods=3) in cleaning.input_outliers
        "long_rest_s": LONG_REST_S,
        "charge_duration_cols": list(cl.CHARGE_DURATION_COLS),
        "charge_duration_prefixes": list(cl.CHARGE_DURATION_PREFIXES),
        "skipped_cv_s": SKIPPED_CV_S,
        "clip_z": CLIP_Z,
    }


def serve_meta(fp: FieldPredictor) -> dict[str, Any]:
    m = fp.meta
    o = m["ood"]
    cells = m["cells"]
    return {
        "model_version": m.get("model_version", "itransformer field"),
        "protocol": fp.protocol,
        "feature_set": fp.feature_set,
        "channels": list(fp.channels),
        "inputs": list(fp.inputs),
        "optional_inputs": list(sf.OPTIONAL_INPUTS),
        "derived_from": dict(sf.DERIVED_FROM),
        "scaler": {
            "mean": [float(m["scaler"]["mean"][c]) for c in fp.channels],
            "scale": [float(m["scaler"]["scale"][c]) for c in fp.channels],
        },
        "min_cycles": sf.MIN_CYCLES,
        "max_cycles": sf.MAX_CYCLES,
        "theta": sf.THETA,
        "useful_frac": sf.USEFUL_FRAC,
        "tasks": {
            t: {
                "lookback": b.lookback,
                "horizons": list(b.horizons),
                "quantiles": list(b.members[0].quantiles),
                "alpha": b.alpha,
                "cqr_correction": b.correction,
                "n_members": len(b.members),
            }
            for t, b in fp.tasks.items()
        },
        "ood": {
            "method": o["method"],
            "mean": [float(v) for v in o["mean"]],
            "precision": np.linalg.pinv(np.asarray(o["cov"], dtype=np.float64)).tolist(),
            "threshold": float(o["threshold"]),
            "inner_false_alarm": o.get("inner_false_alarm"),
        },
        "cleaning": cleaning_constants(),
        "cells": {"train": cells["train"], "heldout": cells["heldout"]},
        "heldout": m.get("heldout", {}),
        "display": {
            "toyota_test2_coverage": 0.66,
            "notes": [
                "Field models are protocol-specific: use the one that matches your charging "
                "protocol and cell type.",
                "Intervals are conformal (CQR, 90 %) but only calibrated for cells like the "
                "training cells.",
            ],
        },
    }
