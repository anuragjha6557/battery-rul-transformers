"""Standalone Phase 4 dashboard app (branch ``phase-4-coherence``): raw vs coherent outputs.

A separate FastAPI app; it does not modify or replace :mod:`battery_rul.serve.api` (the live
API on ``main``). It reuses that module's read-only helpers (model location, demo cells, upload
parsing, signal series) and serves ``phase4_dashboard.html``.

Every prediction returns both views of the same upload (:class:`CoherentFieldPredictor`):
``raw`` = the deployed model exactly as on ``main``; ``coherent`` = the ADR-0024
post-processing, which was evaluated and **not adopted**.

Run locally (MODEL_DIR defaults to artifacts/web/field):
    uv run uvicorn battery_rul.serve.phase4_app:app --port 8766
then open http://localhost:8766/
"""

from __future__ import annotations

import time
from functools import lru_cache
from typing import Any

import pandas as pd
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from battery_rul.serve import api as base_api
from battery_rul.serve.coherent_field import CoherentFieldPredictor
from battery_rul.serve.field import MAX_CYCLES, MIN_CYCLES, PROTOCOLS, InputError

app = FastAPI(
    title="Battery RUL field API: Phase 4 (branch)",
    version="phase4",
    description="Deployed (raw) vs ADR-0024 coherent outputs, side by side. Local only.",
)


@lru_cache(maxsize=len(PROTOCOLS))
def coherent(protocol: str) -> CoherentFieldPredictor:
    return CoherentFieldPredictor(base_api.predictor(protocol))


@lru_cache(maxsize=1)
def _page() -> str:
    from importlib.resources import files

    return (files("battery_rul.serve") / "phase4_dashboard.html").read_text(encoding="utf-8")


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse("/dashboard")


@app.get("/dashboard", include_in_schema=False)
def dashboard() -> HTMLResponse:
    return HTMLResponse(_page())


@app.get("/health")
def health() -> dict[str, Any]:
    return {"status": "ok", "api_version": "phase4", "protocols": base_api.available()}


@app.get("/examples")
def examples() -> dict[str, Any]:
    return base_api.examples()


async def _serve(
    protocol: str, df: pd.DataFrame, cell: str | None, extra: dict[str, Any] | None
) -> JSONResponse:
    t0 = time.perf_counter()
    if protocol not in PROTOCOLS:
        raise HTTPException(404, f"unknown protocol {protocol!r}; use one of {PROTOCOLS}")
    if protocol not in base_api.available():
        raise HTTPException(503, f"model files for {protocol!r} are not available")
    if len(df) > MAX_CYCLES:
        raise HTTPException(413, f"{len(df)} cycles > limit {MAX_CYCLES}")
    try:
        out = coherent(protocol).predict(df)
    except InputError as e:
        return JSONResponse({"detail": str(e)}, status_code=400)
    body: dict[str, Any] = {
        "cell_id": cell,
        "api_version": "phase4",
        "latency_ms": base_api._ms(t0),
        "signals": base_api._signals(df),
        **out,
    }
    if extra:
        body["example"] = extra
    return JSONResponse(body)


@app.get("/try/{protocol}")
async def try_example(
    protocol: str,
    cell: str | None = Query(None),
    cycles: int | None = Query(None, ge=MIN_CYCLES),
) -> JSONResponse:
    cands = [m for m in base_api.demo_cells() if m["protocol"] == protocol]
    if cell is not None:
        cands = [m for m in cands if m["cell"].lower() == cell.lower()]
    if not cands:
        raise HTTPException(404, f"no demo cell {cell!r} for {protocol!r}; see GET /examples")
    meta = cands[0]
    full = pd.read_csv(base_api.examples_dir() / f"{meta['name']}.csv")
    df = full if cycles is None else full.iloc[:cycles]
    n = len(full)
    extra = {
        "cell": meta["cell"],
        "label": meta.get("label"),
        "cycles_used": len(df),
        "cycles_available": n,
        "note": "Held out from training.",
    }
    if "soh_measured" in full.columns:
        extra["measured"] = base_api._series(full, "soh_measured")
    return await _serve(protocol, df, str(meta["cell"]), extra)


@app.post("/predict/{protocol}")
async def predict(protocol: str, request: Request) -> JSONResponse:
    try:
        df, cell = await base_api._read_table(request)
    except InputError as e:
        return JSONResponse({"detail": str(e)}, status_code=400)
    return await _serve(protocol, df, cell, None)
