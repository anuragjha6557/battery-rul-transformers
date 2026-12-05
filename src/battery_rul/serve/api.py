"""HTTP API for the field models (ADR-0023): FastAPI app + AWS Lambda handler. CPU only, no torch.

Serves :class:`battery_rul.serve.field.OnnxFieldPredictor`, the same ONNX graphs, meta and
Python pre-processing as the browser demo, parity-tested against the torch training path.

Endpoints
---------
``GET /health``
    Liveness plus the protocols whose model files are present (models are not loaded).
``GET /protocols``
    Input contract per protocol: required/optional columns, lookbacks, horizons, limits.
``POST /predict/{protocol}``
    Body: JSON ``{"cell_id": "...", "cycles": [{"cycle_idx": 1, ...}, ...]}`` (one object per
    cycle) or ``text/csv`` with a header row. Returns :meth:`FieldPredictor.predict` output plus
    ``cell_id``, ``latency_ms`` and ``api_version``. Errors: 400 invalid input, 404 unknown
    protocol, 413 more than ``MAX_CYCLES`` rows, 503 model files missing.

Model location (read once per process)
--------------------------------------
``MODEL_URI=s3://bucket/prefix/`` copies ``<prefix>/<protocol>/*`` to ``MODEL_CACHE``
(default ``/tmp/models``) with boto3 (present in the Lambda runtime). Otherwise ``MODEL_DIR``
(default ``artifacts/web/field``, the output of ``scripts/export_onnx_field.py``).

Observability
-------------
Each request prints one JSON line to stdout (CloudWatch Logs on Lambda): protocol, status,
n_cycles, latency, SOH/RUL and interval widths, usefulness and OOD flags. The uploaded
signals are never logged. ``infra/template.yaml`` turns these lines into metrics.
"""

from __future__ import annotations

import io
import json
import os
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from battery_rul.serve.field import (
    MAX_CYCLES,
    MIN_CYCLES,
    OPTIONAL_INPUTS,
    PROTOCOLS,
    InputError,
    OnnxFieldPredictor,
)

API_VERSION = "1"
MAX_BODY_BYTES = 6_000_000  #: Lambda Function URL payload limit (6 MB)
META = "field_serve_meta.json"

app = FastAPI(
    title="Battery RUL field API",
    version=API_VERSION,
    description="SOH now, SOH forecast and RUL with 90 % conformal intervals from BMS signals.",
)


def _sync_s3(uri: str, dest: Path) -> Path:
    import boto3  # Lambda runtime ships boto3; not a package dependency

    bucket, _, prefix = uri.removeprefix("s3://").partition("/")
    prefix = prefix.rstrip("/") + "/"
    s3 = boto3.client("s3")
    pages = s3.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
    for page in pages:
        for obj in page.get("Contents", []):
            rel = obj["Key"][len(prefix) :]
            if not rel or rel.endswith("/"):
                continue
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists() or target.stat().st_size != obj["Size"]:
                s3.download_file(bucket, obj["Key"], str(target))
    return dest


@lru_cache(maxsize=1)
def model_root() -> Path:
    uri = os.environ.get("MODEL_URI", "")
    if uri.startswith("s3://"):
        return _sync_s3(uri, Path(os.environ.get("MODEL_CACHE", "/tmp/models")))
    return Path(os.environ.get("MODEL_DIR", "artifacts/web/field"))


def available() -> list[str]:
    root = model_root()
    return [p for p in PROTOCOLS if (root / p / META).exists()]


@lru_cache(maxsize=len(PROTOCOLS))
def predictor(protocol: str) -> OnnxFieldPredictor:
    return OnnxFieldPredictor(model_root() / protocol)


def _log(record: dict[str, Any]) -> None:
    print(json.dumps({"event": "predict", **record}, default=float), flush=True)


def _summary(out: dict[str, Any]) -> dict[str, Any]:
    """Aggregates only; never the uploaded signals."""
    soh, rul, fc = out["soh_now"], out["rul"], out["forecast"]
    last = fc[-1] if fc else {}
    return {
        "soh": round(soh["soh"], 5),
        "soh_width": round(soh["hi"] - soh["lo"], 5),
        "soh_useful": soh["useful"],
        "forecast_last_h": last.get("horizon"),
        "forecast_last_width": round(last["hi"] - last["lo"], 5) if last else None,
        "forecast_useful_share": round(sum(f["useful"] for f in fc) / len(fc), 4) if fc else None,
        "rul": round(rul["cycles"], 2),
        "rul_width": round(rul["hi"] - rul["lo"], 2),
        "already_below_threshold": rul["already_below_threshold"],
        "is_ood": out["ood"]["is_ood"],
        "n_ood_flags": len(out["ood"]["flags"]),
        "n_cleaned": int(sum(out["cleaning"].values())),
    }


async def _read_table(request: Request) -> tuple[pd.DataFrame, str | None]:
    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        raise HTTPException(413, f"body larger than {MAX_BODY_BYTES} bytes")
    ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if ctype in ("text/csv", "text/plain"):
        try:
            return pd.read_csv(io.BytesIO(body)), None
        except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as e:
            raise InputError(f"could not parse the CSV body: {e}") from e
    try:
        payload = json.loads(body or b"null")
    except json.JSONDecodeError as e:
        raise InputError(f"body is not valid JSON: {e.msg}") from e
    if not isinstance(payload, dict) or not isinstance(payload.get("cycles"), list):
        raise InputError('expected a JSON object {"cycles": [{"cycle_idx": ..., ...}, ...]}')
    rows = payload["cycles"]
    if not all(isinstance(r, dict) for r in rows):
        raise InputError("every element of 'cycles' must be an object (one cycle)")
    cell = payload.get("cell_id")
    return pd.DataFrame(rows), None if cell is None else str(cell)


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "api_version": API_VERSION, "protocols": available()}


@app.get("/protocols")
def protocols() -> dict[str, Any]:
    out = {}
    for p in available():
        m = json.loads((model_root() / p / META).read_text())
        out[p] = {
            "model_version": m.get("model_version"),
            "required_columns": m["inputs"],
            "optional_columns": list(OPTIONAL_INPUTS),
            "lookback": {t: v["lookback"] for t, v in m["tasks"].items()},
            "forecast_horizons": m["tasks"]["forecast"]["horizons"],
            "coverage": 1 - m["tasks"]["forecast"]["alpha"],
            "min_cycles": MIN_CYCLES,
            "max_cycles": MAX_CYCLES,
        }
    return out


@app.post("/predict/{protocol}")
async def predict(protocol: str, request: Request) -> JSONResponse:
    t0 = time.perf_counter()
    rec: dict[str, Any] = {"protocol": protocol}
    try:
        if protocol not in PROTOCOLS:
            raise HTTPException(404, f"unknown protocol {protocol!r}; use one of {PROTOCOLS}")
        if protocol not in available():
            raise HTTPException(503, f"model files for {protocol!r} are not available")
        df, cell = await _read_table(request)
        rec["n_cycles"] = len(df)
        if len(df) > MAX_CYCLES:
            raise HTTPException(413, f"{len(df)} cycles > limit {MAX_CYCLES}")
        out = predictor(protocol).predict(df)
    except InputError as e:
        rec |= {"status": 400, "error": "input", "latency_ms": _ms(t0)}
        _log(rec)
        return JSONResponse({"detail": str(e)}, status_code=400)
    except HTTPException as e:
        rec |= {"status": e.status_code, "error": "http", "latency_ms": _ms(t0)}
        _log(rec)
        raise
    except Exception as e:  # logged for the error alarm, then FastAPI's 500
        rec |= {"status": 500, "error": type(e).__name__, "latency_ms": _ms(t0)}
        _log(rec)
        raise
    ms = _ms(t0)
    rec |= {"status": 200, "latency_ms": ms, **_summary(out)}
    _log(rec)
    return JSONResponse(
        {"cell_id": cell, "api_version": API_VERSION, "latency_ms": ms, **out}, status_code=200
    )


def _ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000, 2)


def _lambda_handler() -> Any:
    from mangum import Mangum

    return Mangum(app, lifespan="off")


def handler(event: dict[str, Any], context: Any) -> Any:
    """AWS Lambda entry point (container image ``CMD``)."""
    global _MANGUM
    if _MANGUM is None:
        _MANGUM = _lambda_handler()
    return _MANGUM(event, context)


_MANGUM: Any = None
