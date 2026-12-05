"""Download the deployed field ONNX bundle (ADR-0022/0023) from the public HF Space, pinned.

The Space holds exactly what ``scripts/export_onnx_field.py`` wrote (``field/<protocol>/`` with
``field_serve_meta.json`` and ``{soh,forecast,rul}.onnx``); the API serves the same files. Used
by the CI container test and the AWS deploy workflow (weights are never committed to git).

Usage: uv run --no-project --with huggingface_hub python serving/fetch_models.py \
           --revision <space commit sha> --out models_dl
Writes <out>/field/<protocol>/... and prints the protocols found.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from huggingface_hub import snapshot_download

SPACE = "anurag6557/battery-rul-itransformer-v2"
PROTOCOLS = ("nasa", "calce", "toyota")
FILES = ("field_serve_meta.json", "soh.onnx", "forecast.onnx", "rul.onnx")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--revision", required=True, help="Space commit SHA (pinned, not a branch)")
    ap.add_argument("--out", default="models_dl")
    args = ap.parse_args()
    out = Path(args.out)
    snapshot_download(
        SPACE,
        repo_type="space",
        revision=args.revision,
        allow_patterns=[f"field/{p}/{f}" for p in PROTOCOLS for f in FILES],
        local_dir=out,
    )
    missing = [f"{p}/{f}" for p in PROTOCOLS for f in FILES if not (out / "field" / p / f).exists()]
    if missing:
        raise SystemExit(f"missing from the Space at {args.revision}: {missing}")
    print("field models:", ", ".join(PROTOCOLS), "->", out / "field")


if __name__ == "__main__":
    main()
