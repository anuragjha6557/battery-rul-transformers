"""HTTP API contract (ADR-0023) on a tiny exported ONNX field model."""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from test_onnx_parity import assert_same_prediction, build_onnx_dir, upload

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
pytest.importorskip("onnxruntime")

from fastapi.testclient import TestClient

from battery_rul.serve import api
from battery_rul.serve.field import FieldPredictor


@pytest.fixture(scope="module")
def deployed(tmp_path_factory: pytest.TempPathFactory) -> tuple[FieldPredictor, Path]:
    tmp = tmp_path_factory.mktemp("api")
    fp, onnx_dir = build_onnx_dir(tmp)
    root = tmp / "models"
    shutil.copytree(onnx_dir, root / "nasa")  # the tiny meta's protocol is "nasa"
    return fp, root


@pytest.fixture
def client(
    deployed: tuple[FieldPredictor, Path], monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    monkeypatch.delenv("MODEL_URI", raising=False)
    monkeypatch.setenv("MODEL_DIR", str(deployed[1]))
    api.model_root.cache_clear()
    api.predictor.cache_clear()
    yield TestClient(api.app)
    api.model_root.cache_clear()
    api.predictor.cache_clear()


def _rows(fp: FieldPredictor, k: int | None = None) -> list[dict[str, Any]]:
    df = upload()
    df = df[[c for c in fp.inputs if c in df.columns]]
    df = df if k is None else df.iloc[:k]
    return json.loads(df.to_json(orient="records"))


def _log_lines(text: str) -> list[dict]:
    return [json.loads(x) for x in text.splitlines() if x.startswith("{")]


def test_health_and_protocols(client: TestClient) -> None:
    h = client.get("/health").json()
    assert h["status"] == "ok" and h["protocols"] == ["nasa"]
    p = client.get("/protocols").json()
    assert set(p) == {"nasa"}
    assert p["nasa"]["required_columns"][0] == "cycle_idx"
    assert set(p["nasa"]["lookback"]) == {"soh", "forecast", "rul"}


def test_predict_json_equals_predictor(
    client: TestClient, deployed: tuple[FieldPredictor, Path], capsys: pytest.CaptureFixture
) -> None:
    fp = deployed[0]
    rows = _rows(fp)
    r = client.post("/predict/nasa", json={"cell_id": "C9", "cycles": rows})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["cell_id"] == "C9" and body["latency_ms"] >= 0 and body["api_version"] == "1"
    ref = fp.predict(upload()[[c for c in fp.inputs if c in upload().columns]])
    got = {k: v for k, v in body.items() if k not in ("cell_id", "latency_ms", "api_version")}
    assert_same_prediction(json.loads(json.dumps(ref)), got)

    logs = _log_lines(capsys.readouterr().out)
    assert len(logs) == 1 and logs[0]["status"] == 200 and logs[0]["event"] == "predict"
    assert logs[0]["n_cycles"] == len(rows)
    # aggregates only: no per-cycle signal values or column names in the log line
    assert "cycles" not in logs[0] and not set(fp.inputs[1:]) & set(logs[0])


def test_predict_csv_body(client: TestClient, deployed: tuple[FieldPredictor, Path]) -> None:
    fp = deployed[0]
    df = upload()[[c for c in fp.inputs if c in upload().columns]]
    r = client.post(
        "/predict/nasa", content=df.to_csv(index=False), headers={"content-type": "text/csv"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["cell_id"] is None
    assert r.json()["soh_now"]["soh"] == pytest.approx(fp.predict(df)["soh_now"]["soh"], abs=1e-5)


@pytest.mark.parametrize(
    ("kwargs", "status"),
    [
        ({"json": {"cycles": [{"cycle_idx": 1}, {"cycle_idx": 2}]}}, 400),  # too short
        ({"json": {"rows": []}}, 400),  # wrong shape
        ({"json": {"cycles": [1, 2, 3]}}, 400),  # not objects
        ({"content": "{not json", "headers": {"content-type": "application/json"}}, 400),
    ],
)
def test_bad_input_is_400(
    client: TestClient, kwargs: dict, status: int, capsys: pytest.CaptureFixture
) -> None:
    r = client.post("/predict/nasa", **kwargs)
    assert r.status_code == status and r.json()["detail"]
    assert _log_lines(capsys.readouterr().out)[-1]["status"] == status


def test_unknown_and_unavailable_protocol(client: TestClient) -> None:
    assert client.post("/predict/tesla", json={"cycles": []}).status_code == 404
    assert client.post("/predict/toyota", json={"cycles": []}).status_code == 503


def test_too_many_cycles_is_413(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(api, "MAX_CYCLES", 10)
    rows = [{"cycle_idx": i} for i in range(1, 12)]
    assert client.post("/predict/nasa", json={"cycles": rows}).status_code == 413


def test_lambda_handler_function_url_event(
    deployed: tuple[FieldPredictor, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    pytest.importorskip("mangum")
    monkeypatch.setenv("MODEL_DIR", str(deployed[1]))
    api.model_root.cache_clear()
    api.predictor.cache_clear()
    event = function_url_event("GET", "/health")
    res = api.handler(event, None)
    assert res["statusCode"] == 200 and json.loads(res["body"])["protocols"] == ["nasa"]


def function_url_event(method: str, path: str, body: str = "") -> dict[str, Any]:
    """Minimal Lambda Function URL (payload v2.0) event."""
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": path,
        "rawQueryString": "",
        "headers": {"content-type": "application/json", "host": "localhost"},
        "requestContext": {
            "http": {
                "method": method,
                "path": path,
                "sourceIp": "127.0.0.1",
                "protocol": "HTTP/1.1",
            },
            "requestId": "test",
            "stage": "$default",
        },
        "body": body,
        "isBase64Encoded": False,
    }


@pytest.fixture
def examples(
    deployed: tuple[FieldPredictor, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    fp = deployed[0]
    df = upload()[[c for c in fp.inputs if c in upload().columns]]
    df.to_csv(tmp_path / "nasa_C9.csv", index=False)
    demos = [
        {"name": "nasa_C9", "protocol": "nasa", "cell": "C9", "split": "test", "n_cycles": len(df)},
        {"name": "toyota_x", "protocol": "toyota", "cell": "x", "n_cycles": 5},  # no model
    ]
    (tmp_path / "demos.json").write_text(json.dumps(demos))
    monkeypatch.setenv("EXAMPLES_DIR", str(tmp_path))
    return tmp_path


def test_examples_and_try(
    client: TestClient, deployed: tuple[FieldPredictor, Path], examples: Path
) -> None:
    ex = client.get("/examples").json()["examples"]
    assert [e["cell"] for e in ex] == ["C9"]  # the toyota demo has no model here
    assert ex[0]["try"] == "/try/nasa?cell=C9"

    fp = deployed[0]
    df = upload()[[c for c in fp.inputs if c in upload().columns]]
    r = client.get("/try/nasa", params={"cell": "c9"})  # case-insensitive
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["cell_id"] == "C9" and body["example"]["cycles_used"] == len(df)
    assert body["soh_now"]["soh"] == pytest.approx(fp.predict(df)["soh_now"]["soh"], abs=1e-5)

    r = client.get("/try/nasa", params={"cycles": 20})
    assert r.status_code == 200 and r.json()["n_cycles"] == 20
    assert r.json()["example"]["cycles_used"] == 20
    assert r.json()["soh_now"]["soh"] == pytest.approx(
        fp.predict(df.iloc[:20])["soh_now"]["soh"], abs=1e-5
    )


def test_try_errors_and_docs(client: TestClient, examples: Path) -> None:
    assert client.get("/try/nasa", params={"cell": "nope"}).status_code == 404
    assert client.get("/try/tesla").status_code == 404
    assert client.get("/try/nasa", params={"cycles": 2}).status_code == 422  # below MIN_CYCLES
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/dashboard"
    assert client.get("/docs").status_code == 200
    page = client.get("/dashboard")
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    assert "<title>Battery Health Check</title>" in page.text and 'fetch("examples")' in page.text
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/try/{protocol}", "/examples", "/predict/{protocol}"} <= set(paths)


def test_try_trajectory_returns_chart_data(
    client: TestClient, deployed: tuple[FieldPredictor, Path], examples: Path
) -> None:
    fp = deployed[0]
    df = upload()[[c for c in fp.inputs if c in upload().columns]].copy()
    df["soh_measured"] = 1.0 - df["cycle_idx"] / 1000  # reference column, never an input
    df.to_csv(examples / "nasa_C9.csv", index=False)
    body = client.get("/try/nasa", params={"cycles": 30, "trajectory": 5}).json()
    path = body["soh_path"]
    assert 2 <= len(path) <= 5 and path[-1]["cycle"] == body["last_cycle"]
    assert path[-1]["soh"] == pytest.approx(body["soh_now"]["soh"], abs=1e-9)
    meas = body["example"]["measured"]
    assert len(meas) == len(df) and meas[0] == [
        float(df.cycle_idx.iloc[0]),
        1.0 - df.cycle_idx.iloc[0] / 1000,
    ]
    assert body["signals"] and all(len(s["points"]) >= 2 for s in body["signals"])
    # the reference column must not change the prediction
    plain = client.get("/try/nasa", params={"cycles": 30}).json()
    assert plain["soh_now"]["soh"] == pytest.approx(body["soh_now"]["soh"], abs=1e-12)
    assert "soh_path" not in plain and "measured" not in plain["example"]
    up = client.post("/predict/nasa", params={"trajectory": 4}, json={"cycles": _rows(fp)})
    assert up.status_code == 200 and len(up.json()["soh_path"]) >= 2
