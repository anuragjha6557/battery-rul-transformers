"""Serving size / latency benchmark (ADR-0023): torch vs ONNX FP32 vs ONNX INT8, single thread.

Per protocol, on the committed demo uploads (``app/examples/field/<protocol>_*.csv``):

* artifact size: the deployed torch members (``artifacts/deploy_field``) vs the ONNX graphs
  (``artifacts/web/field``) vs their INT8 dynamic quantisation (``onnxruntime.quantization``);
* cold load: constructing the predictor (reads meta, loads every model);
* warm latency of a full ``predict`` (validate + clean + scale + 3 tasks + CQR + OOD) on the
  whole upload, p50 / p99 over ``--reps`` calls, one thread (Lambda at 2 GB has ~1 vCPU);
* deviation from torch: max |difference| over all numbers of the prediction JSON (SOH as a
  fraction, RUL in cycles, relative to max(1, |value|)).

No training: it reuses deployed weights and exported graphs. INT8 is reported, not deployed.

Usage: uv run python scripts/benchmark_serving.py [--reps 50]
Writes reports/tables/serving_benchmark.{csv,md}.
"""

from __future__ import annotations

import argparse
import shutil
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from battery_rul.serve.field import PROTOCOLS, TASKS, FieldPredictor, OnnxFieldPredictor

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = ROOT / "artifacts" / "deploy_field"
ONNX = ROOT / "artifacts" / "web" / "field"
EXAMPLES = ROOT / "app" / "examples" / "field"
OUT = ROOT / "reports" / "tables" / "serving_benchmark"


def _numbers(d: Any, p: str = "") -> dict[str, float]:
    if isinstance(d, dict):
        return {k2: v for k, x in d.items() for k2, v in _numbers(x, f"{p}.{k}").items()}
    if isinstance(d, list):
        return {k2: v for i, x in enumerate(d) for k2, v in _numbers(x, f"{p}[{i}]").items()}
    if isinstance(d, float) and not p.startswith((".ood", ".heldout")):
        return {p: d}
    return {}


def max_dev(ref: dict, got: dict) -> float:
    a, b = _numbers(ref), _numbers(got)
    return max(abs(a[k] - b[k]) / max(1.0, abs(a[k])) for k in a)


def quantise(src: Path, dst: Path) -> None:
    from onnxruntime.quantization import QuantType, quantize_dynamic

    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy(src / "field_serve_meta.json", dst / "field_serve_meta.json")
    for t in TASKS:
        quantize_dynamic(src / f"{t}.onnx", dst / f"{t}.onnx", weight_type=QuantType.QInt8)


def size_mb(paths: list[Path]) -> float:
    return sum(p.stat().st_size for p in paths) / 1e6


def bench(make: Any, uploads: list[pd.DataFrame], reps: int) -> tuple[Any, float, float, float]:
    t0 = time.perf_counter()
    fp = make()
    load_ms = (time.perf_counter() - t0) * 1000
    for df in uploads:  # warm-up
        fp.predict(df)
    times = []
    for i in range(reps):
        df = uploads[i % len(uploads)]
        t0 = time.perf_counter()
        fp.predict(df)
        times.append((time.perf_counter() - t0) * 1000)
    return fp, load_ms, float(np.percentile(times, 50)), float(np.percentile(times, 99))


def graph_ms(fp: Any, uploads: list[pd.DataFrame], reps: int) -> float | None:
    """p50 time of only the 3 ONNX ``session.run`` calls (pre-built windows)."""
    if not isinstance(fp, OnnxFieldPredictor):
        return None
    from battery_rul.serve.field import latest_sample, window_inputs

    feeds = []
    for df in uploads:
        prepared, _, _ = fp.prepare(df)
        for t in TASKS:
            b = fp.tasks[t]
            hist, tab = window_inputs(
                latest_sample(prepared, t, b.lookback, b.horizons, fp.feature_set)
            )
            feeds.append((b.members[0], {"hist": hist, "tab": tab}))
    times = []
    for i in range(reps):
        t0 = time.perf_counter()
        for sess, feed in feeds[(i % len(uploads)) * 3 : (i % len(uploads)) * 3 + 3]:
            sess.run(None, feed)
        times.append((time.perf_counter() - t0) * 1000)
    return float(np.percentile(times, 50))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=50)
    args = ap.parse_args()
    import torch

    torch.set_num_threads(1)
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for proto in PROTOCOLS:
            uploads = [pd.read_csv(f) for f in sorted(EXAMPLES.glob(f"{proto}_*.csv"))]
            n_cyc = int(np.mean([len(u) for u in uploads]))
            q_dir = Path(tmp) / proto
            quantise(ONNX / proto, q_dir)
            variants = {
                "torch (training path)": (
                    lambda p=proto: FieldPredictor(DEPLOY / p),
                    list((DEPLOY / proto).glob("*.pt")),
                ),
                "ONNX FP32 (deployed)": (
                    lambda p=proto: OnnxFieldPredictor(ONNX / p),
                    list((ONNX / proto).glob("*.onnx")),
                ),
                "ONNX INT8 dynamic": (
                    lambda d=q_dir: OnnxFieldPredictor(d),
                    list(q_dir.glob("*.onnx")),
                ),
            }
            ref: list[dict] = []
            for name, (make, files) in variants.items():
                fp, load_ms, p50, p99 = bench(make, uploads, args.reps)
                outs = [fp.predict(u) for u in uploads]
                if not ref:
                    ref = outs
                dev = max(max_dev(r, o) for r, o in zip(ref, outs, strict=True))
                rows.append(
                    {
                        "protocol": proto,
                        "variant": name,
                        "size_mb": round(size_mb(files), 2),
                        "load_ms": round(load_ms, 1),
                        "p50_ms": round(p50, 1),
                        "p99_ms": round(p99, 1),
                        "graph_p50_ms": graph_ms(fp, uploads, args.reps),
                        "max_dev_vs_torch": dev,
                        "cycles_per_upload": n_cyc,
                    }
                )
                print(rows[-1])
    df = pd.DataFrame(rows)
    df.to_csv(OUT.with_suffix(".csv"), index=False)
    lines = [
        "| Protocol | Variant | Size (MB) | Cold load (ms) | p50 (ms) | p99 (ms) "
        "| of which 3 graphs, p50 (ms) | Max deviation vs torch |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in df.itertuples(index=False):
        dev = "reference" if r.variant.startswith("torch") else f"{r.max_dev_vs_torch:.1e}"
        g = "" if pd.isna(r.graph_p50_ms) else f"{r.graph_p50_ms:.1f}"
        lines.append(
            f"| {r.protocol} | {r.variant} | {r.size_mb:.1f} | {r.load_ms:.0f} | "
            f"{r.p50_ms:.1f} | {r.p99_ms:.1f} | {g} | {dev} |"
        )
    note = (
        f"\nFull `predict` (validate, clean, scale, SOH + forecast + RUL, CQR, OOD) on the demo "
        f"uploads, one CPU thread, {args.reps} warm calls; "
        "deviation = max |difference| over the prediction JSON (SOH fraction; RUL relative to "
        "max(1, cycles)). The first torch load also imports torch. "
        "Generated by `scripts/benchmark_serving.py`.\n"
    )
    OUT.with_suffix(".md").write_text("\n".join(lines) + "\n" + note)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
