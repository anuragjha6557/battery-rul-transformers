"""Data and figures for the Phase 4 site (separate HF Space) and the repo (no training).

Writes
* ``web_phase4/data/showcase.json``: every result table the showcase page charts, read from
  ``reports/tables`` (ADR-0024/0025 outputs) and the deployed held-out scores;
* ``web_phase4/data/traj/<cell>.json`` + ``cells.json``: for each held-out demo cell, at every
  cycle: lab-measured SOH, the live model's SOH estimate and RUL (``artifacts/web/field``),
  and the Phase 4 model's raw and V2 values (``artifacts/web/phase4``), plus the true RUL;
* ``reports/figures/phase4/*.png``: static versions of the key charts.

Usage: uv run python scripts/make_phase4_site.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from battery_rul.serve import coherence as co
from battery_rul.serve.coherent_field import CoherentFieldPredictor
from battery_rul.serve.field import OnnxFieldPredictor

ROOT = Path(__file__).resolve().parents[1]
T = ROOT / "reports" / "tables"
FIG = ROOT / "reports" / "figures" / "phase4"
SITE = ROOT / "web_phase4" / "data"
EX = ROOT / "app" / "examples" / "field"
EOL = ROOT / "app" / "examples" / "traj_field"
DEPLOY_FOLD = {"nasa": "B0018", "calce": "CS2_38", "toyota": "official"}
MAXP = 500


def _r(x: object, d: int = 4) -> object:
    if isinstance(x, float):
        return None if not np.isfinite(x) else round(x, d)
    return x


def _records(df: pd.DataFrame, d: int = 4) -> list[dict]:
    return [{k: _r(v, d) for k, v in r.items()} for r in df.to_dict(orient="records")]


# ------------------------------------------------------------------ trajectories
def _series(cp: CoherentFieldPredictor, df: pd.DataFrame) -> dict[str, np.ndarray]:
    prepared, _, _ = cp.base.prepare(df)
    o, x, _ = cp._all_origins(prepared, "soh")
    _, r, _ = cp._all_origins(prepared, "rul")
    return {"origin": o, "soh": x[:, 0], "rul": r[:, 0]}


def _jit(o: np.ndarray, p: np.ndarray, t: np.ndarray) -> float:
    ok = np.isfinite(t) & np.isfinite(p)
    return co.jitter(o[ok], p[ok], t[ok]) if ok.sum() > 2 else float("nan")


def trajectories() -> list[dict]:
    demos = json.loads((EX / "demos.json").read_text())
    (SITE / "traj").mkdir(parents=True, exist_ok=True)
    live = {
        p: CoherentFieldPredictor(OnnxFieldPredictor(ROOT / "artifacts/web/field" / p))
        for p in DEPLOY_FOLD
    }
    p4 = {
        p: CoherentFieldPredictor(OnnxFieldPredictor(ROOT / "artifacts/web/phase4" / p))
        for p in DEPLOY_FOLD
    }
    index = []
    for d in demos:
        df = pd.read_csv(EX / f"{d['name']}.csv")
        proto = d["protocol"]
        a, b = _series(live[proto], df), _series(p4[proto], df)
        st = p4[proto].v2
        assert st is not None and np.array_equal(a["origin"], b["origin"])
        o = b["origin"].astype(float)
        s = co.ema(b["soh"], float(st["alpha_soh"]))
        r_v2 = co.smooth_eol(o, b["rul"], float(st["alpha_eol"]))
        r_v2[s < co.THETA] = 0.0
        meas = df.set_index("cycle_idx")["soh_measured"].reindex(b["origin"]).to_numpy(dtype=float)
        eol = json.loads((EOL / f"{d['name']}_eol.json").read_text())["eol_cycle"]
        true_rul = (
            np.where(o < eol, eol - o, np.nan) if np.isfinite(eol) else np.full(len(o), np.nan)
        )
        ok_s, ok_r = np.isfinite(meas), np.isfinite(true_rul)

        def rmse(p: np.ndarray, ok: np.ndarray = ok_s) -> float:
            return float(np.sqrt(np.mean((p[ok] - meas[ok]) ** 2)) * 100)  # noqa: B023

        def mae(p: np.ndarray) -> float:
            return float(np.mean(np.abs(p[ok_r] - true_rul[ok_r]))) if ok_r.any() else float("nan")  # noqa: B023

        metrics = {
            "soh_rmse": {"live": rmse(a["soh"]), "p4_raw": rmse(b["soh"]), "p4_v2": rmse(s)},
            "soh_jitter": {
                k: _jit(o, v, meas) * 100
                for k, v in (("live", a["soh"]), ("p4_raw", b["soh"]), ("p4_v2", s))
            },
            "rul_mae": {"live": mae(a["rul"]), "p4_raw": mae(b["rul"]), "p4_v2": mae(r_v2)},
            "rul_jitter": {
                k: _jit(o, v, true_rul)
                for k, v in (("live", a["rul"]), ("p4_raw", b["rul"]), ("p4_v2", r_v2))
            },
        }
        idx = np.unique(np.linspace(0, len(o) - 1, min(MAXP, len(o))).round().astype(int))
        cols = {
            "cycle": o,
            "measured": meas,
            "live_soh": a["soh"],
            "p4_soh": b["soh"],
            "p4_v2_soh": s,
            "true_rul": true_rul,
            "live_rul": a["rul"],
            "p4_rul": b["rul"],
            "p4_v2_rul": r_v2,
        }
        payload = {
            "name": d["name"],
            "protocol": proto,
            "cell": d["cell"],
            "label": d.get("label"),
            "eol_cycle": eol,
            "n_cycles": len(df),
            "metrics": {k: {kk: _r(vv, 3) for kk, vv in v.items()} for k, v in metrics.items()},
            "series": {k: [_r(float(v[i]), 5) for i in idx] for k, v in cols.items()},
        }
        (SITE / "traj" / f"{d['name']}.json").write_text(json.dumps(payload, separators=(",", ":")))
        index.append(
            {
                k: payload[k]
                for k in ("name", "protocol", "cell", "label", "eol_cycle", "n_cycles", "metrics")
            }
        )
        print(d["name"], {k: v for k, v in payload["metrics"].items()})
    (SITE / "cells.json").write_text(json.dumps(index, indent=1))
    return index


# ------------------------------------------------------------------ showcase tables
def showcase(index: list[dict]) -> dict:
    out: dict = {}
    lc = pd.read_csv(T / "field_lc.csv")
    out["learning_curve"] = _records(
        lc.groupby(["task", "split", "model", "n"]).rmse.agg(["mean", "std"]).reset_index()
    )
    sig = pd.read_csv(T / "field_diag_signals.csv")
    out["signals"] = _records(sig, 3)
    out["shap"] = _records(pd.read_csv(T / "field_diag_shap.csv"), 3)
    err = pd.read_csv(T / "field_diag_errors.csv")
    err = (
        err[err.task == "soh"]
        .groupby(["model", "dataset", "split"])[["rmse", "fast_share"]]
        .mean()
        .reset_index()
    )
    out["error_structure"] = _records(err, 3)
    keep = [
        "rmse_a",
        "rmse_f",
        "mae_r",
        "gap",
        "jit_a",
        "jit_r",
        "cov_a",
        "cov_f",
        "cov_r",
        "useful_f",
    ]
    rows = []
    for feats in ("abs", "rel"):
        v = pd.read_csv(T / f"field_coherence_v2_{feats}.csv")
        g = v.groupby(["model", "dataset", "split"])[
            [f"{k}_{o}" for k in keep for o in ("raw", "coh")] + ["real_step"]
        ].mean()
        rows.append(g.reset_index().assign(features=feats))
    out["variants"] = _records(pd.concat(rows), 4)
    out["selection"] = _records(pd.read_csv(T / "best_field_version.csv"), 3)
    # deployed demo-fold comparison: live (field_final iTransformer seed 0) vs Phase 4 (raw, V2)
    v_abs = pd.read_csv(T / "field_coherence_v2_abs.csv")
    live = v_abs[(v_abs.model == "itransformer") & (v_abs.seed == 0)]
    live = live[live.apply(lambda r: r.fold == DEPLOY_FOLD[r.dataset], axis=1)]
    dep = []
    for proto in DEPLOY_FOLD:
        h = pd.read_csv(ROOT / "artifacts/deploy/phase4" / proto / "heldout_v2.csv")
        lv = live[live.dataset == proto]
        for sp, g in h.groupby("split"):
            lg = lv[lv.split == sp]
            row = {"dataset": proto, "split": sp}
            for k in ("rmse_a", "rmse_f", "mae_r", "gap", "jit_a", "jit_r", "cov_f"):
                row[f"{k}_live"] = lg[f"{k}_raw"].mean()
                row[f"{k}_p4_raw"] = g[f"{k}_raw"].mean()
                row[f"{k}_p4_v2"] = g[f"{k}_coh"].mean()
            dep.append(row)
    out["deployed"] = _records(pd.DataFrame(dep), 4)
    out["cells"] = index
    meta = {
        p: json.loads((ROOT / "artifacts/deploy/phase4" / p / "field_meta.json").read_text())[
            "coherence"
        ]
        for p in DEPLOY_FOLD
    }
    out["v2_settings"] = {
        p: {k: m[k] for k in ("alpha_soh", "tau", "alpha_eol")} for p, m in meta.items()
    }
    (SITE / "showcase.json").write_text(json.dumps(out, separators=(",", ":")))
    return out


# ------------------------------------------------------------------ figures
def figures(data: dict) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIG.mkdir(parents=True, exist_ok=True)
    blue, orange, grey, red = "#2a78d6", "#eb6834", "#898781", "#d03b3b"
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})

    # 1 learning curve
    lc = pd.DataFrame(data["learning_curve"])
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.4), sharey=False)
    for ax, sp in zip(axes, ("test1", "test2"), strict=True):
        for m, c in (("itransformer", blue), ("lgbm", orange), ("lstm", "#1baf7a")):
            g = lc[(lc.task == "soh") & (lc.split == sp) & (lc.model == m)].sort_values("n")
            ax.errorbar(g.n, g["mean"], yerr=g["std"], marker="o", color=c, label=m, capsize=3)
        ax.set_title(f"Toyota {sp}: SOH error vs training cells")
        ax.set_xlabel("training cells")
        ax.set_ylabel("RMSE (% SOH)")
    axes[0].legend(frameon=False)
    fig.tight_layout()
    fig.savefig(FIG / "learning_curve.png", dpi=150)
    plt.close(fig)

    # 2 relative features: raw error abs vs rel per family
    v = pd.DataFrame(data["variants"])
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.4))
    conds = [("nasa", "test"), ("calce", "test"), ("toyota", "test1"), ("toyota", "test2")]
    for ax, (k, name) in zip(
        axes,
        (
            ("rmse_a", "SOH now RMSE (% SOH)"),
            ("rmse_f", "Forecast h50 RMSE (% SOH)"),
            ("mae_r", "RUL MAE (cycles)"),
        ),
        strict=True,
    ):
        xs = np.arange(len(conds))
        for i, (m, c) in enumerate((("itransformer", blue), ("lgbm", orange), ("lstm", "#1baf7a"))):
            for feats, alpha in (("abs", 0.35), ("rel", 1.0)):
                vals = [
                    v[(v.model == m) & (v.features == feats) & (v.dataset == d) & (v.split == s)][
                        f"{k}_raw"
                    ].mean()
                    for d, s in conds
                ]
                ax.bar(
                    xs + i * 0.27 + (0.12 if feats == "rel" else 0),
                    vals,
                    0.12,
                    color=c,
                    alpha=alpha,
                    label=f"{m} {feats}" if k == "rmse_a" else None,
                )
        ax.set_xticks(xs + 0.33, ["NASA", "CALCE", "T test1", "T test2"])
        ax.set_title(name)
    axes[0].legend(frameon=False, fontsize=7, ncol=2)
    fig.suptitle("Cell-relative features (solid) vs absolute (faded)")
    fig.tight_layout()
    fig.savefig(FIG / "relative_features.png", dpi=150)
    plt.close(fig)

    # 3 deployed live vs Phase 4
    dep = pd.DataFrame(data["deployed"])
    fig, axes = plt.subplots(1, 4, figsize=(13, 3.4))
    labels = [
        f"{r.dataset} {r.split}".replace("toyota", "Toyota").replace(" test", "")
        for r in dep.itertuples()
    ]
    for ax, (k, name) in zip(
        axes,
        (
            ("rmse_a", "SOH now RMSE"),
            ("rmse_f", "Forecast h50 RMSE"),
            ("mae_r", "RUL MAE"),
            ("gap", "Estimate→forecast jump"),
        ),
        strict=True,
    ):
        xs = np.arange(len(dep))
        for i, (col, c, lab) in enumerate(
            (
                (f"{k}_live", grey, "live model"),
                (f"{k}_p4_raw", "#86b6ef", "Phase 4 raw"),
                (f"{k}_p4_v2", blue, "Phase 4 V2"),
            )
        ):
            ax.bar(xs + i * 0.27, dep[col], 0.26, color=c, label=lab)
        ax.set_xticks(xs + 0.27, labels, fontsize=8)
        ax.set_title(name)
    axes[0].legend(frameon=False, fontsize=8)
    fig.suptitle("Held-out demo cells: live model vs Phase 4 (lower is better)")
    fig.tight_layout()
    fig.savefig(FIG / "live_vs_phase4.png", dpi=150)
    plt.close(fig)

    # 4 trajectories for 3 cells
    names = ["nasa_B0018", "calce_CS2_38", "toyota_b3c44"]
    fig, axes = plt.subplots(2, 3, figsize=(13, 6.2))
    for j, n in enumerate(names):
        tr = json.loads((SITE / "traj" / f"{n}.json").read_text())["series"]
        cyc = np.array(tr["cycle"], dtype=float)
        f = lambda k, tr=tr: np.array([np.nan if v is None else v for v in tr[k]], dtype=float)  # noqa: E731
        ax = axes[0, j]
        ax.plot(cyc, f("measured") * 100, color=grey, lw=1, label="measured")
        ax.plot(cyc, f("live_soh") * 100, color=orange, lw=1, alpha=0.8, label="live model")
        ax.plot(cyc, f("p4_v2_soh") * 100, color=blue, lw=1.6, label="Phase 4 V2")
        ax.axhline(80, color=red, ls="--", lw=1)
        ax.set_title(n.replace("_", " "))
        ax.set_ylabel("SOH (%)")
        ax = axes[1, j]
        ax.plot(cyc, f("true_rul"), color=grey, lw=1.2, label="true RUL")
        ax.plot(cyc, f("live_rul"), color=orange, lw=1, alpha=0.8, label="live model")
        ax.plot(cyc, f("p4_v2_rul"), color=blue, lw=1.6, label="Phase 4 V2")
        ax.set_xlabel("cycle")
        ax.set_ylabel("RUL (cycles)")
    axes[0, 0].legend(frameon=False, fontsize=8)
    axes[1, 0].legend(frameon=False, fontsize=8)
    fig.suptitle("Every cycle of three held-out cells: SOH estimate (top) and RUL (bottom)")
    fig.tight_layout()
    fig.savefig(FIG / "trajectories.png", dpi=150)
    plt.close(fig)
    print("figures:", sorted(p.name for p in FIG.glob("*.png")))


def main() -> None:
    SITE.mkdir(parents=True, exist_ok=True)
    index = trajectories()
    data = showcase(index)
    figures(data)


if __name__ == "__main__":
    main()
