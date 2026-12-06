"""ADR-0024 Stage B: score coherent, smooth field outputs against the raw heads (post hoc).

For every ``field_final`` model x dataset x fold x seed, the stored predictions of the three
heads are combined with :mod:`battery_rul.serve.coherence`:

* B1 causal EMA of the SOH estimate (alpha chosen on inner-validation RMSE);
* B2 forecast anchored at the smoothed estimate;
* B3 RUL from the anchored forecast's 80 % crossing, else the RUL head (never earlier than the
  forecast allows), with the predicted EOL cycle smoothed (alpha chosen on inner-validation MAE).

Intervals: the raw interval shifted by the same offset, then one CQR correction per horizon fitted
on inner-validation predictions (raw intervals get the same treatment, for a fair comparison).
Every choice reads inner-validation frames only (``coherence.require_inner``).

Outputs: reports/tables/field_coherence.csv (per cell and seed), field_coherence.md (summary,
paired differences with cluster-bootstrap CIs, and the ADR-0024 adoption verdict).
Usage: uv run python scripts/field_coherence.py
"""

from __future__ import annotations

import os
from pathlib import Path

import mlflow
import numpy as np
import pandas as pd

from battery_rul.eval.stats import cluster_bootstrap_ci
from battery_rul.serve import coherence as co
from battery_rul.uq.conformal import cqr_correction
from battery_rul.uq.metrics_uq import wide_to_long

ALPHA = 0.1
H_EVAL = 50
OUT = Path("reports/tables/field_coherence")
MODELS = ("itransformer", "lstm", "lgbm", "transformer", "patchtst", "elasticnet")
KEY = ["cell_id", "split", "origin_cycle"]


def _art(run_id: str, name: str) -> pd.DataFrame | None:
    try:
        return pd.read_parquet(
            mlflow.artifacts.download_artifacts(run_id=run_id, artifact_path=name)
        )
    except Exception:
        return None


def _long(p: pd.DataFrame, inner: bool) -> pd.DataFrame:
    """Long frame with every origin that has a prediction. ``y`` is NaN where the target is
    masked (beyond the cell's data or a dropped label); predictions are kept there, since the
    model makes them (needed for smoothing and for the anchored path near end of life)."""
    p = p.assign(split="inner") if inner else p[p.origin_policy == "all"]
    d = wide_to_long(p, ALPHA)
    if d["lo"].isna().all():
        raise ValueError("point-only model: no interval")
    d = d[np.isfinite(d["point"])].copy()
    d.loc[~d["mask"].astype(bool) | ~np.isfinite(d["y"]), "y"] = np.nan
    d["lo"], d["hi"] = np.fmin(d["lo"], d["hi"]), np.fmax(d["lo"], d["hi"])
    return d


def _cqr(inner: pd.DataFrame, lo: str, hi: str) -> float:
    co.require_inner(inner)
    ok = np.isfinite(inner[lo]) & np.isfinite(inner[hi]) & np.isfinite(inner["y"])
    return float(
        cqr_correction(
            inner.y[ok].to_numpy(), inner[lo][ok].to_numpy(), inner[hi][ok].to_numpy(), ALPHA
        )
    )


def smooth_soh(a_in: pd.DataFrame, a_te: pd.DataFrame) -> tuple[float, pd.DataFrame, pd.DataFrame]:
    co.require_inner(a_in)

    def score(al: float) -> float:
        s = co.ema_by_group(a_in, "point", al, ["cell_id", "inner_fold"])
        ok = a_in.y.notna()
        return float(np.sqrt(np.mean((s[ok] - a_in.y[ok]) ** 2)))

    al, _ = co.choose_alpha(score)
    out = []
    for d, grp in ((a_in, ["cell_id", "inner_fold"]), (a_te, ["cell_id", "split"])):
        d = d.copy()
        d["s"] = co.ema_by_group(d, "point", al, grp)
        d["lo_s"], d["hi_s"] = d.lo + (d.s - d.point), d.hi + (d.s - d.point)
        out.append(d)
    a_in, a_te = out
    c_raw, c_coh = _cqr(a_in, "lo", "hi"), _cqr(a_in, "lo_s", "hi_s")
    for d in (a_in, a_te):
        d["lo_r"], d["hi_r"] = d.lo - c_raw, d.hi + c_raw
        d["lo_c"], d["hi_c"] = d.lo_s - c_coh, d.hi_s + c_coh
    return al, a_in, a_te


def anchor(
    f: pd.DataFrame, a: pd.DataFrame, keys: list[str], tau: float = float("inf")
) -> pd.DataFrame:
    """Wide per origin (flat columns ``point_h``, ``A_h``, ...): raw F(h), anchored A(h) and the
    shifted quantiles, joined to the smoothed estimate ``s`` and the raw estimate ``x``."""
    hz = sorted(int(h) for h in f.horizon.unique())
    w = f.pivot_table(index=keys, columns="horizon", values=["point", "lo", "hi", "y"])
    w.columns = [f"{v}_{int(h)}" for v, h in w.columns]
    w = w.dropna(subset=[f"point_{h}" for h in hz])
    s = a.set_index(keys)[["s", "point", "y"]].rename(columns={"point": "x", "y": "y0"})
    w = w.join(s, how="inner")
    pt = w[[f"point_{h}" for h in hz]].to_numpy()
    anch, offs = co.anchor_forecast_decay(w["s"].to_numpy(), pt, hz, tau)
    for j, h in enumerate(hz):
        w[f"A_{h}"] = anch[:, j]
        w[f"lo_a_{h}"] = w[f"lo_{h}"] + offs[:, j]
        w[f"hi_a_{h}"] = w[f"hi_{h}"] + offs[:, j]
    w.attrs["hz"] = hz
    return w


def calib_forecast(w_in: pd.DataFrame, w_te: pd.DataFrame) -> None:
    for h in w_te.attrs["hz"]:
        if f"y_{h}" not in w_in:
            continue
        inn = pd.DataFrame(
            {
                "y": w_in[f"y_{h}"],
                "lo": w_in[f"lo_{h}"],
                "hi": w_in[f"hi_{h}"],
                "lo_a": w_in[f"lo_a_{h}"],
                "hi_a": w_in[f"hi_a_{h}"],
                "inner_fold": 0,
            }
        ).dropna(subset=["y"])
        c_raw, c_coh = _cqr(inn, "lo", "hi"), _cqr(inn, "lo_a", "hi_a")
        for w in (w_in, w_te):
            w[f"lo_r_{h}"], w[f"hi_r_{h}"] = w[f"lo_{h}"] - c_raw, w[f"hi_{h}"] + c_raw
            w[f"lo_c_{h}"], w[f"hi_c_{h}"] = w[f"lo_a_{h}"] - c_coh, w[f"hi_a_{h}"] + c_coh


def choose_tau(f_in: pd.DataFrame, a_in: pd.DataFrame, keys: list[str]) -> float:
    """ADR-0025 B2': decay constant by inner-validation RMSE over all horizons."""
    co.require_inner(f_in)

    def score(tau: float) -> float:
        w = anchor(f_in, a_in, keys, tau)
        errs = [
            ((w[f"A_{h}"] - w[f"y_{h}"]) ** 2).dropna().mean()
            for h in w.attrs["hz"]
            if f"y_{h}" in w
        ]
        return float(np.sqrt(np.nanmean(errs)))

    scores = {t: score(t) for t in co.TAUS}
    return min(co.TAUS, key=lambda t: (scores[t], -t))


def coherent_rul(
    r: pd.DataFrame, w: pd.DataFrame, keys: list[str], crossing: bool = True
) -> pd.DataFrame:
    hz = w.attrs["hz"]
    acols = [f"A_{h}" for h in hz]
    j = r.set_index(keys).join(w[["s", *acols]], how="left")
    have = j["s"].notna() & j[acols].notna().all(axis=1)
    if not crossing:  # ADR-0025 B3': the RUL head itself (smoothed later), no crossing
        have = have & False
    r0 = j["point"].to_numpy(dtype=float).copy()
    if have.any():
        rr, _ = co.rul_from_forecast(
            j.loc[have, "s"].to_numpy(),
            j.loc[have, acols].to_numpy(),
            hz,
            j.loc[have, "point"].to_numpy(),
        )
        r0[have.to_numpy()] = rr
    j["r0"] = r0
    j["covered"] = have
    return j.reset_index()


def smooth_rul(
    r_in: pd.DataFrame, r_te: pd.DataFrame, zero_below: bool = False
) -> tuple[float, pd.DataFrame, pd.DataFrame]:
    co.require_inner(r_in)

    def apply(d: pd.DataFrame, al: float, grp: list[str]) -> pd.Series:
        out = pd.Series(np.nan, index=d.index)
        for _, g in d.groupby(grp):
            g = g.sort_values("origin_cycle")
            out.loc[g.index] = co.smooth_eol(g.origin_cycle.to_numpy(), g.r0.to_numpy(), al)
        return out

    al, _ = co.choose_alpha(
        lambda a: float(np.nanmean(np.abs(apply(r_in, a, ["cell_id", "inner_fold"]) - r_in.y)))
    )
    for d, grp in ((r_in, ["cell_id", "inner_fold"]), (r_te, ["cell_id", "split"])):
        d["R"] = apply(d, al, grp)
        if zero_below:  # ADR-0025 B3': past end of life by the smoothed estimate
            d.loc[d["s"] < co.THETA, "R"] = 0.0
        d["lo_s"], d["hi_s"] = d.lo + (d.R - d.point), d.hi + (d.R - d.point)
    c_raw, c_coh = _cqr(r_in, "lo", "hi"), _cqr(r_in, "lo_s", "hi_s")
    for d in (r_in, r_te):
        d["lo_r"], d["hi_r"] = d.lo - c_raw, d.hi + c_raw
        d["lo_c"], d["hi_c"] = (d.lo_s - c_coh).clip(lower=0), d.hi_s + c_coh
    return al, r_in, r_te


def per_cell(a: pd.DataFrame, w: pd.DataFrame, r: pd.DataFrame, meta: dict) -> list[dict]:
    hz = w.attrs["hz"]
    h1, he = hz[0], (H_EVAL if H_EVAL in hz else hz[len(hz) // 2])
    wt = w.reset_index()
    rows = []
    for (cell, split), g in a.groupby(["cell_id", "split"]):
        g = g.sort_values("origin_cycle")
        g = g[g.y.notna()]
        fw = wt[(wt.cell_id == cell) & (wt.split == split)].sort_values("origin_cycle")
        rr = r[(r.cell_id == cell) & (r.split == split) & (r.y > 0)].sort_values("origin_cycle")
        cov = lambda y, lo, hi: float(np.mean((y >= lo) & (y <= hi))) if len(y) else np.nan  # noqa: E731
        ye = fw[f"y_{he}"]
        ok = ye.notna()
        dist = (fw[f"point_{he}"] - 0.8).clip(lower=0.005)
        dist_a = (fw[f"A_{he}"] - 0.8).clip(lower=0.005)
        y1 = fw[f"y_{h1}"]
        rows.append(
            {
                **meta,
                "cell": cell,
                "split": split,
                "h_eval": he,
                "rmse_a_raw": np.sqrt(np.mean((g.point - g.y) ** 2)) * 100,
                "rmse_a_coh": np.sqrt(np.mean((g.s - g.y) ** 2)) * 100,
                "cov_a_raw": cov(g.y, g.lo_r, g.hi_r),
                "cov_a_coh": cov(g.y, g.lo_c, g.hi_c),
                "jit_a_raw": co.jitter(g.origin_cycle, g.point, g.y) * 100,
                "jit_a_coh": co.jitter(g.origin_cycle, g.s, g.y) * 100,
                "rmse_f_raw": np.sqrt(np.mean((fw[f"point_{he}"][ok] - ye[ok]) ** 2)) * 100,
                "rmse_f_coh": np.sqrt(np.mean((fw[f"A_{he}"][ok] - ye[ok]) ** 2)) * 100,
                "cov_f_raw": cov(ye[ok], fw[f"lo_r_{he}"][ok], fw[f"hi_r_{he}"][ok]),
                "cov_f_coh": cov(ye[ok], fw[f"lo_c_{he}"][ok], fw[f"hi_c_{he}"][ok]),
                "useful_f_raw": float(
                    np.mean(((fw[f"hi_r_{he}"] - fw[f"lo_r_{he}"]) < 0.5 * dist)[ok])
                ),
                "useful_f_coh": float(
                    np.mean(((fw[f"hi_c_{he}"] - fw[f"lo_c_{he}"]) < 0.5 * dist_a)[ok])
                ),
                "gap_raw": float(np.mean(np.abs(fw[f"point_{h1}"] - fw["x"]))) * 100,
                "gap_coh": float(np.mean(np.abs(fw[f"A_{h1}"] - fw["s"]))) * 100,
                "real_step": float(np.mean(np.abs(y1 - fw["y0"]).dropna())) * 100,
                "mae_r_raw": float(np.mean(np.abs(rr.point - rr.y))) if len(rr) else np.nan,
                "mae_r_coh": float(np.mean(np.abs(rr.R - rr.y))) if len(rr) else np.nan,
                "cov_r_raw": cov(rr.y, rr.lo_r, rr.hi_r),
                "cov_r_coh": cov(rr.y, rr.lo_c, rr.hi_c),
                "jit_r_raw": co.jitter(rr.origin_cycle, rr.point, rr.y) if len(rr) > 1 else np.nan,
                "jit_r_coh": co.jitter(rr.origin_cycle, rr.R, rr.y) if len(rr) > 1 else np.nan,
                "rul_from_forecast": float(rr.covered.mean()) if len(rr) else np.nan,
            }
        )
    return rows


def run_group(runs: pd.DataFrame, meta: dict, variant: str = "v1") -> list[dict]:
    ids = {t: runs[runs["params.task"] == t].run_id.iloc[0] for t in ("soh", "forecast", "rul")}
    te = {t: _art(i, "predictions.parquet") for t, i in ids.items()}
    inn = {t: _art(i, "inner_val_predictions.parquet") for t, i in ids.items()}
    if any(v is None for v in [*te.values(), *inn.values()]):
        return []
    try:
        a_in, a_te = _long(inn["soh"], True), _long(te["soh"], False)
        f_in, f_te = _long(inn["forecast"], True), _long(te["forecast"], False)
        r_in, r_te = _long(inn["rul"], True), _long(te["rul"], False)
    except ValueError:  # point-only model: no interval
        return []
    al_a, a_in, a_te = smooth_soh(a_in, a_te)
    kin, kte = ["cell_id", "inner_fold", "origin_cycle"], KEY
    v2 = variant == "v2"
    tau = choose_tau(f_in, a_in, kin) if v2 else float("inf")
    w_in, w_te = anchor(f_in, a_in, kin, tau), anchor(f_te, a_te, kte, tau)
    calib_forecast(w_in, w_te)
    r_in = coherent_rul(r_in, w_in, kin, crossing=not v2)
    r_te = coherent_rul(r_te, w_te, kte, crossing=not v2)
    al_r, r_in, r_te = smooth_rul(r_in, r_te, zero_below=v2)
    return per_cell(a_te, w_te, r_te, {**meta, "alpha_soh": al_a, "alpha_eol": al_r, "tau": tau})


def summarize(df: pd.DataFrame) -> str:
    pairs = [
        ("rmse_a", "F-A RMSE"),
        ("rmse_f", "F-B RMSE h50"),
        ("mae_r", "RUL MAE"),
        ("gap", "gap"),
        ("jit_a", "SOH jitter"),
        ("jit_r", "RUL jitter"),
        ("cov_a", "F-A cov"),
        ("cov_f", "F-B cov"),
        ("cov_r", "RUL cov"),
        ("useful_f", "useful h50"),
    ]
    lines = ["# ADR-0024 Stage B: raw heads vs coherent outputs (field_final, test cells)\n"]
    hdr = (
        "| data | model | "
        + " | ".join(f"{n} raw → coh" for _, n in pairs)
        + " | real step | alpha soh / eol |"
    )
    for split_key, g in df.groupby(["dataset", "split"]):
        lines += [
            f"\n## {split_key[0]} {split_key[1]}\n",
            hdr,
            "|---|---|" + "---|" * (len(pairs) + 2),
        ]
        for model, mg in g.groupby("model"):
            cells = []
            for k, _ in pairs:
                a, b = mg[f"{k}_raw"].mean(), mg[f"{k}_coh"].mean()
                cells.append(f"{a:.2f} → **{b:.2f}**")
            al = f"{mg.alpha_soh.median():g} / {mg.alpha_eol.median():g}"
            lines.append(
                f"| {split_key[0]} | {model} | "
                + " | ".join(cells)
                + f" | {mg.real_step.mean():.2f} | {al} |"
            )
    return "\n".join(lines) + "\n"


def paired_ci(g: pd.DataFrame, k: str) -> tuple[float, float, float]:
    by_cell = {c: (x[f"{k}_coh"] - x[f"{k}_raw"]).dropna().to_numpy() for c, x in g.groupby("cell")}
    by_cell = {c: v for c, v in by_cell.items() if len(v)}
    ci = cluster_bootstrap_ci(by_cell, n_boot=4000)
    return ci.estimate, ci.lo, ci.hi


def verdict(df: pd.DataFrame, model: str = "itransformer") -> str:
    it = df[df.model == model]
    out = [
        f"\n# ADR-0024 adoption rule ({model})\n",
        "| condition | split | result | pass |",
        "|---|---|---|---|",
    ]
    ok_all = True

    def add(cond: str, split: str, res: str, ok: bool) -> None:
        nonlocal ok_all
        ok_all &= bool(ok)
        out.append(f"| {cond} | {split} | {res} | {'yes' if ok else '**no**'} |")

    for (ds, sp), g in it.groupby(["dataset", "split"]):
        tag = f"{ds} {sp}"
        cellm = g.groupby("cell")[["gap_coh", "real_step", "jit_r_raw", "jit_r_coh"]].mean()
        n_ok = int((cellm.gap_coh <= cellm.real_step).sum())
        add(
            "1 gap ≤ real step",
            tag,
            f"{g.gap_coh.mean():.3f} vs {g.real_step.mean():.3f} (cells ok {n_ok}/{len(cellm)})",
            (g.gap_coh.mean() <= g.real_step.mean())
            if ds == "toyota"
            else bool((cellm.gap_coh <= cellm.real_step).all()),
        )
        if ds == "toyota":
            add(
                "2 RUL jitter ≤ 2",
                tag,
                f"{g.jit_r_coh.mean():.2f} (raw {g.jit_r_raw.mean():.2f})",
                g.jit_r_coh.mean() <= 2,
            )
        else:
            k = int((cellm.jit_r_coh < cellm.jit_r_raw).sum())
            add("2 RUL jitter below raw", tag, f"{k}/{len(cellm)} cells", k == len(cellm))
        for key, name in (("rmse_a", "F-A RMSE"), ("rmse_f", "F-B RMSE h50"), ("mae_r", "RUL MAE")):
            if ds == "toyota":
                est, lo, hi = paired_ci(g, key)
                add(f"3 {name} not worse", tag, f"Δ {est:+.3f} [{lo:+.3f}, {hi:+.3f}]", lo <= 0)
            else:
                raw, coh = g[f"{key}_raw"].mean(), g[f"{key}_coh"].mean()
                add(
                    f"3 {name} ≤ +5 %",
                    tag,
                    f"{raw:.2f} → {coh:.2f} ({(coh / raw - 1) * 100:+.1f} %)",
                    coh <= 1.05 * raw,
                )
        for key, name in (("cov_a", "F-A"), ("cov_f", "F-B h50"), ("cov_r", "RUL")):
            raw, coh = g[f"{key}_raw"].mean(), g[f"{key}_coh"].mean()
            if 0.85 <= raw <= 0.95:
                add(
                    f"4 {name} coverage stays in 0.90 ± 0.05",
                    tag,
                    f"{raw:.3f} → {coh:.3f}",
                    0.85 <= coh <= 0.95,
                )
    out.append(
        f"\n**Verdict: {'ADOPT' if ok_all else 'NOT ADOPTED'}** (all conditions must pass).\n"
    )
    return "\n".join(out)


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", choices=["v1", "v2"], default="v1")
    ap.add_argument("--experiment", default="field_final")
    ap.add_argument("--models", nargs="*", default=list(MODELS))
    ap.add_argument("--seeds", nargs="*", type=int, default=None)
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    out = Path(args.out)
    mlflow.set_tracking_uri(
        os.environ.get("MLFLOW_TRACKING_URI", f"sqlite:///{Path.cwd() / 'mlflow.db'}")
    )
    R = mlflow.search_runs(experiment_names=[args.experiment], max_results=10000)
    R = R[R["tags.unit_key"].notna() & R["params.model"].isin(args.models)]
    if args.seeds is not None:
        R = R[R["params.seed"].astype(int).isin(args.seeds)]
    rows = []
    for (model, ds, fold, seed), g in R.groupby(
        ["params.model", "params.dataset", "params.fold", "params.seed"]
    ):
        if set(g["params.task"]) < {"soh", "forecast", "rul"}:
            continue
        meta = {"model": model, "dataset": ds, "fold": fold, "seed": int(seed)}
        rows += run_group(g, meta, args.variant)
    df = pd.DataFrame(rows)
    df.to_csv(out.with_suffix(".csv"), index=False)
    md = summarize(df) + "".join(verdict(df, m) for m in sorted(df.model.unique()))
    out.with_suffix(".md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
