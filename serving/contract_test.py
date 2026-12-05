"""Contract test of the deployed API against the committed parity vectors (ADR-0023). Stdlib only.

Every demo upload in ``tests/web/field_vectors.json`` (CSV text + the Python ``FieldPredictor``
output) is sent to the API; the response must equal the expected prediction (floats within
``TOL``, relative to max(1, |value|)). Also checks ``/health`` and a 400 on a bad upload.

Two targets:

* ``--rie http://localhost:9000``: the container running locally with the Lambda Runtime
  Interface Emulator (CI); requests are wrapped as Lambda Function URL events.
* ``--url https://<id>.lambda-url.<region>.on.aws``: the live Function URL (deploy smoke test).

Usage: python serving/contract_test.py (--rie URL | --url URL) [--vectors PATH] [--limit N]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

TOL = 1e-5
ROOT = Path(__file__).resolve().parents[1]


def _http(url: str, data: bytes | None, ctype: str, method: str) -> tuple[int, Any]:
    req = urllib.request.Request(url, data=data, method=method, headers={"content-type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


class Target:
    def __init__(self, base: str, rie: bool) -> None:
        self.base, self.rie = base.rstrip("/"), rie

    def call(
        self, method: str, path: str, body: str = "", ctype: str = "text/csv"
    ) -> tuple[int, Any]:
        if not self.rie:
            return _http(self.base + path, body.encode() or None, ctype, method)
        path, _, query = path.partition("?")
        event = {
            "version": "2.0",
            "routeKey": "$default",
            "rawPath": path,
            "rawQueryString": query,
            "headers": {"content-type": ctype, "host": "localhost"},
            "requestContext": {
                "http": {"method": method, "path": path, "sourceIp": "127.0.0.1"},
                "requestId": "contract-test",
                "stage": "$default",
            },
            "body": body,
            "isBase64Encoded": False,
        }
        url = self.base + "/2015-03-31/functions/function/invocations"
        status, res = _http(url, json.dumps(event).encode(), "application/json", "POST")
        if status != 200:
            raise RuntimeError(f"Lambda emulator returned {status}: {res}")
        return int(res["statusCode"]), json.loads(res.get("body") or "null")


def compare(expected: Any, got: Any, path: str = "") -> list[str]:
    """Differences between the expected and returned JSON (only keys present in expected)."""
    if path.startswith(".ood.flags"):  # human-readable text with a rounded distance
        return []
    if isinstance(expected, dict):
        if not isinstance(got, dict):
            return [f"{path}: expected an object"]
        return [d for k, v in expected.items() for d in compare(v, got.get(k), f"{path}.{k}")]
    if isinstance(expected, list):
        if not isinstance(got, list) or len(got) != len(expected):
            return [f"{path}: expected a list of {len(expected)}"]
        return [
            d
            for i, (a, b) in enumerate(zip(expected, got, strict=True))
            for d in compare(a, b, f"{path}[{i}]")
        ]
    if isinstance(expected, float) and isinstance(got, (int, float)) and not isinstance(got, bool):
        ok = abs(expected - got) <= TOL * max(1.0, abs(expected))
        return [] if ok else [f"{path}: {got} != {expected}"]
    return [] if expected == got else [f"{path}: {got!r} != {expected!r}"]


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--rie", help="Lambda Runtime Interface Emulator base URL")
    g.add_argument("--url", help="live Function URL")
    ap.add_argument("--vectors", default=str(ROOT / "tests/web/field_vectors.json"))
    ap.add_argument("--limit", type=int, default=0, help="test only the first N vectors")
    args = ap.parse_args()
    t = Target(args.rie or args.url, rie=bool(args.rie))

    status, health = t.call("GET", "/health")
    assert status == 200 and health["status"] == "ok", (status, health)
    print("health:", health)

    vectors = json.loads(Path(args.vectors).read_text())
    if args.limit:
        vectors = vectors[: args.limit]
    failed = 0
    for v in vectors:
        t0 = time.perf_counter()
        status, body = t.call("POST", f"/predict/{v['protocol']}", v["csv"])
        ms = (time.perf_counter() - t0) * 1000
        diffs = [f"HTTP {status}: {body}"] if status != 200 else compare(v["predict"], body)
        failed += bool(diffs)
        tag = "ok  " if not diffs else "FAIL"
        server_ms = body.get("latency_ms") if isinstance(body, dict) else None
        print(f"{tag} {v['name']:<24} round trip {ms:7.1f} ms, server {server_ms} ms")
        for d in diffs[:5]:
            print("     ", d)

    if not t.rie:  # HTML page (the emulator path returns JSON bodies only)
        req = urllib.request.Request(t.base + "/dashboard")
        with urllib.request.urlopen(req, timeout=60) as r:
            page = r.read().decode()
        assert r.status == 200 and "Battery Health Check" in page, "dashboard not served"
        print("dashboard: ok")
    status, ex = t.call("GET", "/examples")
    assert status == 200 and ex["examples"], (status, ex)
    for e in ex["examples"]:
        status, body = t.call("GET", e["try"])
        ok = status == 200 and 0.0 < body["soh_now"]["soh"] < 2.0
        failed += not ok
        soh = body.get("soh_now", {}).get("soh") if isinstance(body, dict) else None
        print(f"{'ok  ' if ok else 'FAIL'} GET {e['try']:<32} SOH {soh}")

    status, body = t.call("POST", "/predict/nasa", "cycle_idx\n1\n2\n")
    assert status == 400, (status, body)
    print("bad upload -> 400:", body["detail"][:80])
    n = len(vectors) + len(ex["examples"])
    k = len(ex["examples"])
    print(f"{n - failed}/{n} checks pass ({len(vectors)} parity vectors, {k} demo cells)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
