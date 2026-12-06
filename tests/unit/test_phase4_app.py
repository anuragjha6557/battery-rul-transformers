"""Phase 4 standalone app: raw view equals the deployed path; coherent view is consistent."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from test_onnx_parity import upload
from test_serving_api import deployed, examples  # noqa: F401  (fixtures)

pytest.importorskip("fastapi")
pytest.importorskip("onnxruntime")

from fastapi.testclient import TestClient

from battery_rul.serve import api, phase4_app
from battery_rul.serve.coherence import ema
from battery_rul.serve.coherent_field import CoherentFieldPredictor
from battery_rul.serve.field import FieldPredictor, OnnxFieldPredictor


@pytest.fixture
def p4(
    deployed: tuple[FieldPredictor, Path],  # noqa: F811
    examples: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    monkeypatch.delenv("MODEL_URI", raising=False)
    monkeypatch.setenv("MODEL_DIR", str(deployed[1]))
    for f in (api.model_root, api.predictor, phase4_app.coherent):
        f.cache_clear()
    yield TestClient(phase4_app.app)
    for f in (api.model_root, api.predictor, phase4_app.coherent):
        f.cache_clear()


def _df(fp: FieldPredictor):  # type: ignore[no-untyped-def]
    d = upload()
    return d[[c for c in fp.inputs if c in d.columns]]


def test_raw_view_equals_deployed_predictor(deployed: tuple[FieldPredictor, Path]) -> None:  # noqa: F811
    op = OnnxFieldPredictor(deployed[1] / "nasa")
    out = CoherentFieldPredictor(op).predict(_df(deployed[0]))
    ref = op.predict(_df(deployed[0]))
    raw = {k: v for k, v in out["raw"].items() if k != "soh_path"}
    assert json.dumps(raw, sort_keys=True, default=float) == json.dumps(
        ref, sort_keys=True, default=float
    )


def test_coherent_view_is_consistent(deployed: tuple[FieldPredictor, Path]) -> None:  # noqa: F811
    op = OnnxFieldPredictor(deployed[1] / "nasa")
    cp = CoherentFieldPredictor(op)
    df = _df(deployed[0])
    out = cp.predict(df)
    c, r = out["coherent"], out["raw"]
    prepared, _, _ = op.prepare(df)
    _, x, _ = cp._all_origins(prepared, "soh")
    # every-origin estimates match the deployed path at the last origin, and the coherent
    # estimate is their causal EMA
    assert x[-1, 0] == pytest.approx(r["soh_now"]["soh"], abs=1e-6)
    assert c["soh_now"]["soh"] == pytest.approx(ema(x[:, 0], cp.alpha_soh)[-1], abs=1e-9)
    assert c["soh_path"][-1]["soh"] == pytest.approx(c["soh_now"]["soh"], abs=1e-9)
    # the forecast starts at the smoothed estimate (up to the head's own one-step slope)
    f = c["forecast"]
    h1, h2 = f[0]["horizon"], f[1]["horizon"]
    slope = (f[1]["soh"] - f[0]["soh"]) / (h2 - h1)
    assert f[0]["soh"] - c["soh_now"]["soh"] == pytest.approx(slope * h1, abs=1e-9)
    assert c["rul"]["lo"] <= c["rul"]["cycles"] <= c["rul"]["hi"]
    if c["soh_now"]["soh"] < 0.8:
        assert c["rul"]["cycles"] == 0.0


def test_app_endpoints_and_page(p4: TestClient) -> None:
    assert p4.get("/health").json()["protocols"] == ["nasa"]
    assert p4.get("/", follow_redirects=False).headers["location"] == "/dashboard"
    page = p4.get("/dashboard")
    assert page.status_code == 200 and "Battery Health Check Phase 4" in page.text
    body = p4.get("/try/nasa", params={"cycles": 30}).json()
    assert {"raw", "coherent", "signals", "example"} <= set(body)
    assert body["raw"]["n_cycles"] == 30 and len(body["coherent"]["soh_path"]) >= 2
    assert p4.get("/try/nasa", params={"cell": "nope"}).status_code == 404
    bad = p4.post("/predict/nasa", json={"cycles": [{"cycle_idx": 1}, {"cycle_idx": 2}]})
    assert bad.status_code == 400
    assert np.isfinite(body["coherent"]["rul"]["cycles"])


def test_existing_app_untouched() -> None:
    """The live API module keeps its own dashboard; the Phase 4 app is a separate object."""
    assert phase4_app.app is not api.app
    assert "Phase 4" not in api._dashboard_html()
