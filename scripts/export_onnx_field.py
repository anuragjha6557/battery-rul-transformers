"""Export the field-mode models (ADR-0022) to ONNX for the browser demo.

For each protocol (``nasa``, ``calce``, ``toyota``) and task (``soh``, ``forecast``, ``rul``) one
ONNX graph averages **all** cross-fit members, exactly as the deployed Python prediction does:

    inputs:  hist (1, L, C+1) float32  scaled channels (NaN/missing -> 0) + validity mask as the
                                       last channel, oldest row first, left-padded with zeros
             tab  (1, 1)      float32  raw log1p(last cycle_idx)
    output:  q    (1, H, Q)    float32 quantiles (SOH fraction or cycles), mean over members of
                                       the member quantiles sorted along Q

Inside the graph, per member: tab standardised with the member's tab_mu/tab_sd, the member module,
target -> output units (soh/forecast: + member y_offset per horizon; rul: x member rul_scale,
clipped at 0), sort along Q (rearrangement); then the mean over members. The point forecast is
the 0.5 quantile of the output, as in ``NeuralModel.predict``.

Also writes, per protocol, ``field_serve_meta.json`` (everything ``web/field.mjs`` needs), and
``tests/web/field_vectors.json`` plus a copy of each meta as ``tests/web/field_serve_meta_<p>.json``
(small, committed): demo uploads as CSV text with the Python
hist/tab tensors, the ONNX outputs and the final ``FieldPredictor.predict`` JSON, for
``tests/web/test_field.mjs``. ONNX vs ``FieldPredictor`` parity is checked on real windows and the
script exits non-zero when it is exceeded.

Needs the demo CSVs from ``scripts/make_field_examples.py``.

Usage: uv run python scripts/export_onnx_field.py [--weights artifacts/deploy_field]
           [--out artifacts/web/field] [--examples app/examples/field]
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from battery_rul.serve import field as sf
from battery_rul.serve.field import FieldPredictor, window_inputs
from battery_rul.serve.onnx_field import export_task, serve_meta

ROOT = Path(__file__).resolve().parents[1]
TOL_FRAC = 1e-5  # soh / forecast, absolute (SOH fraction)
TOL_RUL = 1e-5  # rul, relative to max(1, |value|) in cycles (float32 resolution)
N_PARITY_ORIGINS = 12


def check_parity(fp: FieldPredictor, sessions: dict[str, Any], dfs: list[pd.DataFrame]) -> float:
    """Max |ONNX - FieldPredictor member mean| over prefixes of the demo cells, per task."""
    worst = {t: 0.0 for t in sf.TASKS}
    n = 0
    for df in dfs:
        origins = np.unique(np.linspace(sf.MIN_CYCLES, len(df), N_PARITY_ORIGINS).astype(int))
        for k in origins:
            prepared, _, _ = fp.prepare(df.iloc[:k])
            for task in sf.TASKS:
                ss, pred = fp._predict(task, prepared)
                hist, tab = window_inputs(ss)
                q = sessions[task].run(None, {"hist": hist, "tab": tab})[0]
                ref = pred.quantiles
                scale = np.maximum(1.0, np.abs(ref)) if task == "rul" else 1.0
                worst[task] = max(worst[task], float(np.max(np.abs(q - ref) / scale)))
            n += 1
    for task, tol in (("soh", TOL_FRAC), ("forecast", TOL_FRAC), ("rul", TOL_RUL)):
        if worst[task] > tol:
            raise SystemExit(f"ONNX parity FAILED for {fp.protocol}/{task}: {worst[task]:.2e}")
    print(
        f"  {fp.protocol}: ONNX vs FieldPredictor over {n} windows, max |diff| "
        + ", ".join(f"{t} {v:.1e}" for t, v in worst.items())
        + " (rul relative)"
    )
    return max(worst.values())


# --------------------------------------------------------------------------------------
# JS test vectors
# --------------------------------------------------------------------------------------
def r8(a: Any) -> Any:
    return np.round(np.asarray(a, dtype=np.float64), 8).tolist()


def make_uploads(df: pd.DataFrame, proto: str, name: str) -> list[tuple[str, str, pd.DataFrame]]:
    """Variants of one demo cell: (variant, csv text, frame as pandas reads that text)."""
    n = len(df)
    inputs = [c for c in df.columns if c not in ("cycle_idx", "soh_measured")]

    def csv(d: pd.DataFrame, rename: dict[str, str] | None = None) -> str:
        return d.rename(columns=rename or {}).to_csv(index=False, float_format="%.8g")

    # A: shorter than every lookback, upper-case headers, one signal column blank
    a = df.iloc[:12].copy()
    a["ir_ohm"] = np.nan
    text_a = csv(a, {c: c.upper() for c in a.columns})
    # B: a mid-life prefix, clean
    b = df.iloc[: max(int(0.45 * n), 140)].copy()
    # C: a long prefix with injected outliers (each trips one cleaning rule)
    c = df.iloc[: max(int(0.8 * n), 150)].copy().reset_index(drop=True)
    last = len(c) - 1
    c.loc[last - 9, "ir_ohm"] *= 3.0  # robust z
    c.loc[last - 6, "charge_time_s"] *= 4.0  # charge pause (masks the duration columns)
    c.loc[last - 3, "fld_relax_v0"] = 9.0  # physical range
    c.loc[last - 1, "cv_time_s"] = np.nan  # a blank value (forward filled)
    assert "ir_ohm" in inputs and "charge_time_s" in inputs
    out = []
    for variant, d, text in (("short", a, text_a), ("mid", b, None), ("outliers", c, None)):
        text = text if text is not None else csv(d)
        out.append((f"{name}:{variant}", text, pd.read_csv(io.StringIO(text))))
    return out


def vector_entry(
    fp: FieldPredictor, sessions: dict[str, Any], name: str, text: str, df: pd.DataFrame
) -> dict[str, Any]:
    prepared, _, counts = fp.prepare(df)
    e: dict[str, Any] = {"name": name, "protocol": fp.protocol, "csv": text}
    e["scaled_last"] = r8(prepared.cycles[list(fp.channels)].to_numpy()[-1])
    e["hist"], e["tab"], e["q"] = {}, {}, {}
    for task in sf.TASKS:
        t = fp.tasks[task]
        ss, _ = fp._predict(task, prepared)
        hist, tab = window_inputs(ss)
        q = sessions[task].run(None, {"hist": hist, "tab": tab})[0]
        e["hist"][task] = r8(hist[0])
        e["tab"][task] = r8(tab[0])
        e["q"][task] = r8(q[0])
        assert hist.shape == (1, t.lookback, len(fp.channels) + 1)
    e["predict"] = fp.predict(df)
    e["counts"] = counts
    return e


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", default="artifacts/deploy_field")
    ap.add_argument("--out", default="artifacts/web/field")
    ap.add_argument("--examples", default="app/examples/field")
    ap.add_argument("--vectors", default=str(ROOT / "tests" / "web" / "field_vectors.json"))
    ap.add_argument("--protocols", nargs="*", default=list(sf.PROTOCOLS))
    args = ap.parse_args()
    import onnxruntime as ort

    demos = json.loads((Path(args.examples) / "demos.json").read_text())
    vectors: list[dict[str, Any]] = []
    for proto in args.protocols:
        out = Path(args.out) / proto
        out.mkdir(parents=True, exist_ok=True)
        fp = FieldPredictor(Path(args.weights) / proto)
        print(f"[{proto}] exporting {', '.join(sf.TASKS)}")
        for task in sf.TASKS:
            export_task(fp, task, out)
        sessions = {
            t: ort.InferenceSession(str(out / f"{t}.onnx"), providers=["CPUExecutionProvider"])
            for t in sf.TASKS
        }
        mine = [d for d in demos if d["protocol"] == proto]
        dfs = [pd.read_csv(Path(args.examples) / f"{d['name']}.csv") for d in mine]
        check_parity(fp, sessions, dfs)
        meta_text = json.dumps(serve_meta(fp), indent=1)
        (out / "field_serve_meta.json").write_text(meta_text)
        (Path(args.vectors).parent / f"field_serve_meta_{proto}.json").write_text(meta_text)
        # vectors: one demo cell per protocol (Toyota: b3c44 when present)
        pick = next((i for i, d in enumerate(mine) if d["cell"] == "b3c44"), 0)
        for name, text, df in make_uploads(dfs[pick], proto, mine[pick]["name"]):
            e = vector_entry(fp, sessions, name, text, df)
            vectors.append(e)
            p = e["predict"]
            print(
                f"  vector {name}: {len(df)} rows, counts {p['cleaning']}, "
                f"ood {p['ood']['is_ood']}, soh {p['soh_now']['soh']:.4f}"
            )
        sizes = {f.name: f.stat().st_size // 1024 for f in sorted(out.glob("*"))}
        print(f"  wrote {out}: {sizes} KB")
    if not any(v["predict"]["cleaning"] for v in vectors):
        raise SystemExit("no vector triggers a cleaning rule")
    Path(args.vectors).write_text(json.dumps(vectors, separators=(",", ":")))
    print(f"wrote {args.vectors}: {Path(args.vectors).stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
