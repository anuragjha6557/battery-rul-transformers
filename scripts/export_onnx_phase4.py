"""Export the Phase 4 field models (iTransformer, cell-relative features, V2) to ONNX.

Separate from ``scripts/export_onnx_field.py`` (the live export, unchanged). Differences:
* graphs have a **dynamic batch axis** (``hist (n, L, C+1)``, ``tab (n, 1)`` -> ``q (n, H, Q)``),
  so every origin of an upload is scored in one call (the V2 smoothing needs them all);
* the serve meta carries ``coherence`` (ADR-0025 V2 settings and coherent CQR corrections)
  and the relative-feature definition (``relative``) for the JavaScript port.

Checks: ONNX vs the torch ``FieldPredictor`` on prefixes of the demo cells (raw), and the
coherent output of ``CoherentFieldPredictor`` on the ONNX graphs vs the same on torch-free
serving. Writes ``artifacts/web/phase4/<protocol>/`` and JS test vectors
``tests/web_phase4/phase4_vectors.json`` + ``meta_<protocol>.json``.

Usage: uv run python scripts/export_onnx_phase4.py
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from battery_rul.serve import field as sf
from battery_rul.serve.coherent_field import CoherentFieldPredictor
from battery_rul.serve.field import FieldPredictor, OnnxFieldPredictor, window_inputs
from battery_rul.serve.onnx_field import OPSET, field_wrapper, serve_meta
from battery_rul.tasks.samples import REL_BASELINE_N, REL_EXCLUDE
from export_onnx_field import make_uploads, r8

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = ROOT / "artifacts" / "deploy" / "phase4"
OUT = ROOT / "artifacts" / "web" / "phase4"
EXAMPLES = ROOT / "app" / "examples" / "field"
VEC = ROOT / "tests" / "web_phase4"
TOL = 1e-5


def export_batched(fp: FieldPredictor, task: str, out: Path) -> None:
    import torch

    t = fp.tasks[task]
    w = field_wrapper(t.members, task)
    hist = torch.zeros(2, t.lookback, len(fp.channels) + 1)
    hist[:, :, -1] = 1.0
    torch.onnx.export(
        w,
        (hist, torch.zeros(2, 1)),
        str(out / f"{task}.onnx"),
        input_names=["hist", "tab"],
        output_names=["q"],
        opset_version=OPSET,
        dynamic_axes={"hist": {0: "n"}, "tab": {0: "n"}, "q": {0: "n"}},
        dynamo=False,
    )


def parity(fp: FieldPredictor, op: OnnxFieldPredictor, dfs: list[pd.DataFrame]) -> float:
    worst = 0.0
    for df in dfs:
        for k in np.unique(np.linspace(sf.MIN_CYCLES, len(df), 8).astype(int)):
            prepared, _, _ = fp.prepare(df.iloc[:k])
            for task in sf.TASKS:
                _, ref = fp._predict(task, prepared)
                _, got = op._predict(task, prepared)
                assert ref.quantiles is not None and got.quantiles is not None
                scale = np.maximum(1.0, np.abs(ref.quantiles)) if task == "rul" else 1.0
                worst = max(worst, float(np.max(np.abs(got.quantiles - ref.quantiles) / scale)))
    if worst > TOL:
        raise SystemExit(f"ONNX parity FAILED for {fp.protocol}: {worst:.2e}")
    return worst


def vector(cp: CoherentFieldPredictor, name: str, text: str, df: pd.DataFrame) -> dict[str, Any]:
    op = cp.base
    prepared, _, counts = op.prepare(df)
    out = cp.predict(df)
    e: dict[str, Any] = {"name": name, "protocol": op.protocol, "csv": text, "counts": counts}
    e["scaled"] = r8(prepared.cycles[list(op.channels)].to_numpy())
    e["q_all"], e["origins"] = {}, {}
    for task in sf.TASKS:
        o, _, _ = cp._all_origins(prepared, task)
        q = cp._raw_q[task][0]
        e["origins"][task] = [int(v) for v in o]
        e["q_all"][task] = r8(q)
        if task == "forecast":  # the JS test also rebuilds the last window
            ss = sf.latest_sample(
                prepared, task, op.tasks[task].lookback, op.tasks[task].horizons, op.feature_set
            )
            h, tb = window_inputs(ss)
            e["hist_last_forecast"], e["tab_last"] = r8(h[0]), r8(tb[0])
    e["raw"], e["coherent"] = out["raw"], out["coherent"]
    return e


def main() -> None:
    demos = json.loads((EXAMPLES / "demos.json").read_text())
    VEC.mkdir(parents=True, exist_ok=True)
    vectors = []
    for proto in sf.PROTOCOLS:
        out = OUT / proto
        out.mkdir(parents=True, exist_ok=True)
        fp = FieldPredictor(WEIGHTS / proto)
        for task in sf.TASKS:
            export_batched(fp, task, out)
        meta = serve_meta(fp)
        meta["model_version"] = fp.meta["model_version"]
        meta["coherence"] = fp.meta["coherence"]
        meta["relative"] = {"exclude": list(REL_EXCLUDE), "baseline_n": REL_BASELINE_N}
        meta["display"]["phase4"] = True
        text = json.dumps(meta, indent=1)
        (out / "field_serve_meta.json").write_text(text)
        (VEC / f"meta_{proto}.json").write_text(text)
        op = OnnxFieldPredictor(out)
        mine = [d for d in demos if d["protocol"] == proto]
        dfs = [pd.read_csv(EXAMPLES / f"{d['name']}.csv") for d in mine]
        w = parity(fp, op, dfs)
        cp = CoherentFieldPredictor(op)
        pick = next((i for i, d in enumerate(mine) if d["cell"] == "b3c44"), 0)
        for name, text_, _ in make_uploads(dfs[pick], proto, mine[pick]["name"]):
            df = pd.read_csv(io.StringIO(text_))
            e = vector(cp, name, text_, df)
            vectors.append(e)
            c = e["coherent"]
            raw_soh, v2_soh = e["raw"]["soh_now"]["soh"], c["soh_now"]["soh"]
            rul = c["rul"]["cycles"]
            print(f"  {name}: raw soh {raw_soh:.4f}, V2 soh {v2_soh:.4f}, V2 rul {rul:.1f}")
        print(f"[{proto}] ONNX vs torch max diff {w:.1e}; wrote {out}")
    (VEC / "phase4_vectors.json").write_text(json.dumps(vectors, separators=(",", ":")))
    size = (VEC / "phase4_vectors.json").stat().st_size / 1e6
    print(f"wrote {VEC / 'phase4_vectors.json'}: {size:.2f} MB")


if __name__ == "__main__":
    main()
