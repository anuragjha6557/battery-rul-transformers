"""Assemble and publish the separate Phase 4 Hugging Face Space (static, in-browser ONNX).

The live Space (``anurag6557/battery-rul-itransformer-v2``) is not touched. Staged layout:
  index.html, showcase.html, trajectories.html, *.mjs   <- web_phase4/
  data/                                                <- web_phase4/data (make_phase4_site.py)
  figures/                                             <- reports/figures/phase4
  live/<protocol>/      the live field model (artifacts/web/field), for comparison
  phase4/<protocol>/    the Phase 4 model (artifacts/web/phase4)
  examples/field/       the held-out demo cells
  README.md             Space card

Usage: uv run python scripts/push_phase4_space.py --stage-only [--dest DIR]
       uv run python scripts/push_phase4_space.py [--space-repo anurag6557/battery-rul-phase4]
"""

from __future__ import annotations

import argparse
import shutil
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPACE = "anurag6557/battery-rul-phase4"
CARD = """---
title: Battery RUL Phase 4
emoji: 🔋
colorFrom: blue
colorTo: green
sdk: static
pinned: false
license: mit
short_description: Field battery SOH and RUL, relative features + smoothing
---

# Battery health from BMS signals: Phase 4

Phase 4 of [battery-rul-transformers](https://github.com/anuragjha6557/battery-rul-transformers/tree/phase-4-coherence):
the field iTransformer retrained on **cell-relative features** (each signal measured against the
battery's own first cycles) with **V2 smoothing** (a smoothed SOH estimate, a forecast that
starts from it, a steady RUL), compared with the live model of the
[main demo](https://huggingface.co/spaces/anurag6557/battery-rul-itransformer-v2).

- `index.html`: live dashboard, both models in your browser (ONNX Runtime Web).
- `showcase.html`: results, diagnostics and plots (ADR-0024, ADR-0025).
- `trajectories.html`: every cycle of every held-out test cell.

Selection note: under the pre-registered ADR-0025 rule, LightGBM with relative features ranked
first and V2 was not eligible; this preview shows the owner's deployment choice (shift-robust
iTransformer + V2), with every result on the showcase page.
"""


def stage(dest: Path) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    for f in (ROOT / "web_phase4").glob("*"):
        if f.is_file():
            shutil.copy(f, dest / f.name)
    shutil.copytree(ROOT / "web_phase4" / "data", dest / "data", dirs_exist_ok=True)
    shutil.copytree(ROOT / "reports" / "figures" / "phase4", dest / "figures", dirs_exist_ok=True)
    for kind, src in (("live", "artifacts/web/field"), ("phase4", "artifacts/web/phase4")):
        for p in ("nasa", "calce", "toyota"):
            d = dest / kind / p
            d.mkdir(parents=True, exist_ok=True)
            for f in ("field_serve_meta.json", "soh.onnx", "forecast.onnx", "rul.onnx"):
                shutil.copy(ROOT / src / p / f, d / f)
    ex = dest / "examples" / "field"
    ex.mkdir(parents=True, exist_ok=True)
    for f in (ROOT / "app" / "examples" / "field").glob("*"):
        shutil.copy(f, ex / f.name)
    (dest / "README.md").write_text(CARD)
    return sorted(p for p in dest.rglob("*") if p.is_file())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage-only", action="store_true")
    ap.add_argument("--dest", default=None)
    ap.add_argument("--space-repo", default=SPACE)
    args = ap.parse_args()
    if args.stage_only:
        dest = Path(args.dest or tempfile.mkdtemp(prefix="phase4_space_"))
        files = stage(dest)
        mb = sum(f.stat().st_size for f in files) / 1e6
        print(f"staged {len(files)} files ({mb:.1f} MB) in {dest}")
        return
    from huggingface_hub import HfApi

    with tempfile.TemporaryDirectory() as tmp:
        files = stage(Path(tmp))
        api = HfApi()
        api.create_repo(args.space_repo, repo_type="space", space_sdk="static", exist_ok=True)
        api.upload_folder(
            folder_path=tmp,
            repo_id=args.space_repo,
            repo_type="space",
            commit_message="Phase 4 preview: relative features + V2",
        )
        print(f"published {len(files)} files to https://huggingface.co/spaces/{args.space_repo}")


if __name__ == "__main__":
    main()
