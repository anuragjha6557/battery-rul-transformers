"""PyTorch vs ONNX parity of the field models (ADR-0022, ADR-0023), on a tiny synthetic model.

The ONNX graphs are what the browser demo and the AWS Lambda API serve; this test runs the
export of ``scripts/export_onnx_field.py`` on a 2-epoch model and checks that
:class:`OnnxFieldPredictor` returns the same JSON as the torch :class:`FieldPredictor`.
"""

from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from test_leakage import TEST, _field_cycles
from test_serve_field import _deploy_dir

pytest.importorskip("onnxruntime")
pytest.importorskip("onnx")

from battery_rul.serve.field import TASKS, FieldPredictor, OnnxFieldPredictor
from battery_rul.serve.onnx_field import export_task, serve_meta

ATOL = 1e-5


def build_onnx_dir(tmp_path: Path) -> tuple[FieldPredictor, Path]:
    """Tiny torch deploy dir -> exported ONNX dir (``field_serve_meta.json`` + 3 graphs)."""
    d, _, _ = _deploy_dir(tmp_path / "torch")
    meta = json.loads((d / "field_meta.json").read_text())
    meta["ood"]["method"] = "full"
    meta["cells"] = {"train": [], "heldout": {}}
    (d / "field_meta.json").write_text(json.dumps(meta))
    fp = FieldPredictor(d)
    out = tmp_path / "onnx"
    out.mkdir()
    for task in TASKS:
        export_task(fp, task, out)
    (out / "field_serve_meta.json").write_text(json.dumps(serve_meta(fp)))
    return fp, out


def upload() -> Any:
    one = _field_cycles()
    return one[one["cell_id"] == TEST[0]]


def _flat(d: Any, p: str = "") -> dict[str, Any]:
    if isinstance(d, dict):
        return {k2: v for k, x in d.items() for k2, v in _flat(x, f"{p}.{k}").items()}
    if isinstance(d, list):
        return {k2: v for i, x in enumerate(d) for k2, v in _flat(x, f"{p}[{i}]").items()}
    return {p: d}


def assert_same_prediction(a: dict, b: dict) -> None:
    fa, fb = _flat(a), _flat(b)
    assert fa.keys() == fb.keys()
    for k, va in fa.items():
        vb = fb[k]
        if isinstance(va, float) and not k.startswith(".ood.flags"):
            assert vb == pytest.approx(va, abs=ATOL, rel=ATOL), k
        elif not k.startswith(".ood.flags"):
            assert va == vb, k


def test_onnx_predictor_equals_torch_predictor(tmp_path: Path) -> None:
    fp, onnx_dir = build_onnx_dir(tmp_path)
    op = OnnxFieldPredictor(onnx_dir)
    df = upload()
    inputs = [c for c in fp.inputs if c in df.columns]
    for k in (12, len(df) // 2, len(df)):
        assert_same_prediction(fp.predict(df[inputs].iloc[:k]), op.predict(df[inputs].iloc[:k]))


def test_onnx_quantiles_equal_member_mean(tmp_path: Path) -> None:
    fp, onnx_dir = build_onnx_dir(tmp_path)
    op = OnnxFieldPredictor(onnx_dir)
    prepared, _, _ = fp.prepare(upload()[[c for c in fp.inputs if c in upload().columns]])
    for task in TASKS:
        _, ref = fp._predict(task, prepared)
        _, got = op._predict(task, prepared)
        assert ref.quantiles is not None and got.quantiles is not None
        np.testing.assert_allclose(got.quantiles, ref.quantiles, atol=ATOL, rtol=ATOL)
        np.testing.assert_allclose(got.point, ref.point, atol=ATOL, rtol=ATOL)


def test_onnx_serving_path_never_imports_torch(tmp_path: Path) -> None:
    fp, onnx_dir = build_onnx_dir(tmp_path)
    csv = tmp_path / "upload.csv"
    upload()[[c for c in fp.inputs if c in upload().columns]].to_csv(csv, index=False)
    code = textwrap.dedent(
        f"""
        import sys
        sys.modules["torch"] = None  # any `import torch` now raises ImportError
        import pandas as pd
        from battery_rul.serve.field import OnnxFieldPredictor
        out = OnnxFieldPredictor({str(onnx_dir)!r}).predict(pd.read_csv({str(csv)!r}))
        assert 0.0 < out["soh_now"]["soh"] < 2.0
        print("ok")
        """
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "ok"


def test_soh_path_equals_predict_on_each_prefix(tmp_path: Path) -> None:
    fp, onnx_dir = build_onnx_dir(tmp_path)
    op = OnnxFieldPredictor(onnx_dir)
    df = upload()
    df = df[[c for c in fp.inputs if c in df.columns]]
    path = op.soh_path(df, points=6)
    assert 2 <= len(path) <= 6 and path[-1]["cycle"] == int(df["cycle_idx"].max())
    cycles = df.sort_values("cycle_idx")["cycle_idx"].tolist()
    for p in path:
        k = cycles.index(p["cycle"]) + 1
        ref = op.predict(df.sort_values("cycle_idx").iloc[:k])["soh_now"]
        assert p["soh"] == pytest.approx(ref["soh"], abs=1e-6)
        assert (p["lo"], p["hi"]) == pytest.approx((ref["lo"], ref["hi"]), abs=1e-6)
