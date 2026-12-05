"""HTTP API for the field models (ADR-0023): FastAPI app + AWS Lambda handler. CPU only, no torch.

Serves :class:`battery_rul.serve.field.OnnxFieldPredictor`, the same ONNX graphs, meta and
Python pre-processing as the browser demo, parity-tested against the torch training path.

Endpoints
---------
``GET /health``
    Liveness plus the protocols whose model files are present (models are not loaded).
``GET /protocols``
    Input contract per protocol: required/optional columns, lookbacks, horizons, limits.
``GET /``, ``GET /dashboard``
    ``/`` redirects to the dashboard: a visual page (KPI tiles, SOH chart with estimate,
    forecast and the lab-measured reference, input signals, JSON/CSV downloads) over
    ``/try`` and ``/predict``. ``/docs`` is the interactive API reference.
``GET /examples``, ``GET /try/{protocol}?cell=...&cycles=...``
    Held-out demo cells bundled with the service (``EXAMPLES_DIR``, default
    ``app/examples/field``): ``/try`` runs the model on one of them, so anyone can see a real
    prediction from a browser link. ``cycles`` keeps only the first N cycles (an earlier
    point in the cell's life).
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
from collections.abc import Awaitable, Callable
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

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
DEMOS = "demos.json"  #: written by scripts/make_field_examples.py next to the demo CSVs
_JSON_EXAMPLE = {
    "cell_id": "my-cell",
    "cycles": [
        {"cycle_idx": 1, "cv_time_s": 812.0, "ir_ohm": 0.071, "rest_before_s": 1800.0},
        {"cycle_idx": 2, "cv_time_s": 805.0, "ir_ohm": 0.071, "rest_before_s": 1800.0},
        "... one object per cycle; GET /protocols lists the columns per protocol",
    ],
}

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


def examples_dir() -> Path:
    return Path(os.environ.get("EXAMPLES_DIR", "app/examples/field"))


def demo_cells() -> list[dict[str, Any]]:
    """Bundled held-out demo cells whose CSV and protocol model are both present."""
    d = examples_dir()
    if not (d / DEMOS).exists():
        return []
    have = set(available())
    out = []
    for m in json.loads((d / DEMOS).read_text()):
        if m["protocol"] in have and (d / f"{m['name']}.csv").exists():
            out.append(m)
    return out


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/dashboard")


@lru_cache(maxsize=1)
def _dashboard_html() -> str:
    from importlib.resources import files

    return (files("battery_rul.serve") / "dashboard.html").read_text(encoding="utf-8")


@app.get("/dashboard", include_in_schema=False)
def dashboard() -> HTMLResponse:
    """Visual front end: KPIs, SOH chart (estimate, forecast, measured), signals, downloads."""
    return HTMLResponse(_dashboard_html())


@app.get("/examples", summary="Demo cells you can run with /try")
def examples() -> dict[str, Any]:
    return {
        "examples": [
            {
                "protocol": m["protocol"],
                "cell": m["cell"],
                "split": m.get("split"),
                "n_cycles": m.get("n_cycles"),
                "label": m.get("label"),
                "try": f"/try/{m['protocol']}?cell={m['cell']}",
            }
            for m in demo_cells()
        ]
    }


#: input signals shown on the dashboard (first ones present with data): column -> label, unit
SIGNALS: dict[str, tuple[str, str]] = {
    "fld_win_dq_ah": ("Charge in a fixed voltage window", "Ah"),
    "cv_time_s": ("Constant-voltage charge time", "s"),
    "ir_ohm": ("Internal resistance", "ohm"),
    "fld_relax_v1": ("Relaxation voltage after rest", "V"),
    "fld_relax_dv": ("Relaxation voltage drop", "V"),
    "fld_r_dc": ("Pulse resistance", "ohm"),
    "charge_temp_mean_c": ("Mean charge temperature", "°C"),
    "fld_chg_temp_mean_c": ("Mean charge temperature", "°C"),
}
MAX_POINTS = 400


def _decimate(n: int) -> list[int]:
    if n <= MAX_POINTS:
        return list(range(n))
    import numpy as np

    return sorted(set(np.linspace(0, n - 1, MAX_POINTS).round().astype(int).tolist()))


def _series(df: pd.DataFrame, col: str) -> list[list[float]]:
    """[[cycle, value], ...] for non-missing values, at most MAX_POINTS (for charts)."""
    d = df[["cycle_idx", col]].apply(pd.to_numeric, errors="coerce").dropna()
    d = d.sort_values("cycle_idx")
    a = d.to_numpy(dtype=float)
    return [[float(a[i, 0]), round(float(a[i, 1]), 6)] for i in _decimate(len(a))]


def _signals(df: pd.DataFrame, k: int = 4) -> list[dict[str, Any]]:
    cols = {c.strip().lower(): c for c in df.columns}
    if "cycle_idx" not in cols:
        return []
    d = df.rename(columns={v: k_ for k_, v in cols.items()})
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for col, (label, unit) in SIGNALS.items():
        if col in d.columns and label not in seen and len(out) < k:
            pts = _series(d, col)
            if len(pts) >= 2:
                out.append({"column": col, "label": label, "unit": unit, "points": pts})
                seen.add(label)
    return out


async def _serve(
    protocol: str,
    load: Callable[[], Awaitable[tuple[pd.DataFrame, str | None]]],
    extra: dict[str, Any] | None = None,
    mode: str = "upload",
    trajectory: int = 0,
) -> JSONResponse:
    """Validate, predict, log one JSON line, respond. ``load`` returns (cycles, cell_id)."""
    t0 = time.perf_counter()
    rec: dict[str, Any] = {"protocol": protocol, "mode": mode}
    try:
        if protocol not in PROTOCOLS:
            raise HTTPException(404, f"unknown protocol {protocol!r}; use one of {PROTOCOLS}")
        if protocol not in available():
            raise HTTPException(503, f"model files for {protocol!r} are not available")
        df, cell = await load()
        rec["n_cycles"] = len(df)
        if len(df) > MAX_CYCLES:
            raise HTTPException(413, f"{len(df)} cycles > limit {MAX_CYCLES}")
        fp = predictor(protocol)
        out = fp.predict(df)
        if trajectory:
            out["soh_path"] = fp.soh_path(df, trajectory)
            out["signals"] = _signals(df)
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
    body: dict[str, Any] = {"cell_id": cell, "api_version": API_VERSION, "latency_ms": ms}
    if extra:
        body["example"] = extra
    return JSONResponse({**body, **out}, status_code=200)


@app.get("/try/{protocol}", summary="Run the model on a bundled held-out demo cell")
async def try_example(
    protocol: str,
    cell: str | None = Query(None, description="Demo cell (GET /examples); default: the first"),
    cycles: int | None = Query(
        None, ge=MIN_CYCLES, description="Use only the first N cycles (an earlier life stage)"
    ),
    trajectory: int = Query(
        0, ge=0, le=40, description="Also return the SOH estimate at N points along the history"
    ),
) -> JSONResponse:
    cands = [m for m in demo_cells() if m["protocol"] == protocol]
    if cell is not None:
        cands = [m for m in cands if m["cell"].lower() == cell.lower()]
    meta = cands[0] if cands else None

    async def load() -> tuple[pd.DataFrame, str | None]:
        if meta is None:
            raise HTTPException(404, f"no demo cell {cell!r} for {protocol!r}; see GET /examples")
        df = pd.read_csv(examples_dir() / f"{meta['name']}.csv")
        return (df if cycles is None else df.iloc[:cycles]), str(meta["cell"])

    extra = None
    if meta is not None:
        n = int(meta.get("n_cycles") or 0)
        extra = {
            "cell": meta["cell"],
            "label": meta.get("label"),
            "cycles_used": min(cycles, n) if cycles and n else n,
            "cycles_available": n,
            "note": "Held out from training. Change ?cycles=N to predict from an earlier point.",
        }
        if trajectory:  # the lab-measured SOH of the whole cell, for comparison only
            full = pd.read_csv(examples_dir() / f"{meta['name']}.csv")
            if "soh_measured" in full.columns:
                extra["measured"] = _series(full, "soh_measured")
    return await _serve(protocol, load, extra, mode="example", trajectory=trajectory)


@app.post(
    "/predict/{protocol}",
    summary="Predict from your own cycle history (JSON rows or CSV)",
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {"example": _JSON_EXAMPLE},
                "text/csv": {
                    "example": "cycle_idx,cv_time_s,ir_ohm,rest_before_s\n1,812,0.071,1800\n"
                },
            },
        }
    },
)
async def predict(
    protocol: str,
    request: Request,
    trajectory: int = Query(
        0, ge=0, le=40, description="Also return the SOH estimate at N points along the history"
    ),
) -> JSONResponse:
    return await _serve(protocol, lambda: _read_table(request), trajectory=trajectory)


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
