"""ADR-0025: pick the best field version by the pre-registered rule.

Inputs (``scripts/field_coherence.py --variant v2`` outputs, seeds 0-2, families iTransformer,
LSTM, LightGBM): ``reports/tables/field_coherence_v2_abs.csv`` (``field_final``, absolute
features) and ``field_coherence_v2_rel.csv`` (``field_rel``, cell-relative features). Each row
is one test cell x seed with raw and V2 (coherent) metrics.

Candidates: family x {abs, rel} x {raw, V2}. V2 is eligible only where it passes ADR-0024's
four conditions for that family and feature set. Every candidate also needs Toyota test1 F-B
h50 coverage within 0.90 +/- 0.05. Score: mean rank over 12 conditions (F-A RMSE, F-B h50 RMSE,
RUL MAE x NASA, CALCE, Toyota test1, test2), each the mean over cells and seeds. Ties: V2 >
raw, then LightGBM < LSTM < iTransformer, then abs. The winner is compared with the deployed
model (iTransformer, abs, raw): paired cluster-bootstrap CIs on Toyota, k-of-4 cell
directions on NASA/CALCE.

Writes reports/tables/best_field_version.{csv,md}.
Usage: uv run python scripts/best_field_version.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import field_coherence as fc
from battery_rul.eval.stats import cluster_bootstrap_ci

T = Path("reports/tables")
METRICS = (("rmse_a", "F-A RMSE"), ("rmse_f", "F-B h50 RMSE"), ("mae_r", "RUL MAE"))
FAMILY_ORDER = {"lgbm": 0, "lstm": 1, "itransformer": 2}
SPLITS = (("nasa", "test"), ("calce", "test"), ("toyota", "test1"), ("toyota", "test2"))


def _load() -> pd.DataFrame:
    parts = []
    for feats in ("abs", "rel"):
        p = T / f"field_coherence_v2_{feats}.csv"
        if p.exists():
            parts.append(pd.read_csv(p).assign(features=feats))
    return pd.concat(parts, ignore_index=True)


def candidates(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (model, feats), g in df.groupby(["model", "features"]):
        v2_ok = "**Verdict: ADOPT**" in fc.verdict(g, model)
        for out in ("raw", "coh"):
            row = {"model": model, "features": feats, "output": "raw" if out == "raw" else "V2"}
            for ds, sp in SPLITS:
                s = g[(g.dataset == ds) & (g.split == sp)]
                for k, _ in METRICS:
                    row[f"{ds}_{sp}_{k}"] = s[f"{k}_{out}"].mean() if len(s) else np.nan
            t1 = g[(g.dataset == "toyota") & (g.split == "test1")][f"cov_f_{out}"].mean()
            row["cov_f_toyota_test1"] = t1
            row["eligible"] = bool((out == "raw" or v2_ok) and 0.85 <= t1 <= 0.95)
            row["v2_passes_rule"] = v2_ok
            rows.append(row)
    c = pd.DataFrame(rows)
    cond = [f"{ds}_{sp}_{k}" for ds, sp in SPLITS for k, _ in METRICS]
    el = c[c.eligible].copy()
    el["mean_rank"] = el[cond].rank(axis=0, method="average").mean(axis=1)
    c = c.merge(
        el[["model", "features", "output", "mean_rank"]],
        how="left",
        on=["model", "features", "output"],
    )
    c["tie"] = list(
        zip(
            c.output.map({"V2": 0, "raw": 1}),
            c.model.map(FAMILY_ORDER),
            c.features.map({"abs": 0, "rel": 1}),
            strict=True,
        )
    )
    return c.sort_values(["mean_rank", "tie"], na_position="last").drop(columns="tie")


def vs_deployed(df: pd.DataFrame, win: pd.Series) -> list[str]:
    dep = df[(df.model == "itransformer") & (df.features == "abs")]
    w = df[(df.model == win.model) & (df.features == win.features)]
    out = "raw" if win.output == "raw" else "coh"
    key = ["dataset", "split", "cell", "seed"]
    lines = [
        "| condition | deployed | winner | difference (winner - deployed) |",
        "|---|---|---|---|",
    ]
    for ds, sp in SPLITS:
        for k, name in METRICS:
            a = dep[(dep.dataset == ds) & (dep.split == sp)][[*key, f"{k}_raw"]]
            b = w[(w.dataset == ds) & (w.split == sp)][[*key, f"{k}_{out}"]]
            a = a.rename(columns={f"{k}_raw": "dep"})
            b = b.rename(columns={f"{k}_{out}": "win"})
            m = a.merge(b, on=key).dropna()
            if m.empty:
                continue
            d = m["win"] - m["dep"]
            if ds == "toyota":
                ci = cluster_bootstrap_ci(
                    {c: x.to_numpy() for c, x in d.groupby(m.cell)}, n_boot=4000
                )
                diff = f"{ci.estimate:+.3f} [{ci.lo:+.3f}, {ci.hi:+.3f}]"
            else:
                per = d.groupby(m.cell).mean()
                diff = f"{d.mean():+.3f} (better in {int((per < 0).sum())}/{len(per)} cells)"
            lines.append(
                f"| {name} · {ds} {sp} | {m['dep'].mean():.2f} | {m['win'].mean():.2f} | {diff} |"
            )
    return lines


def main() -> None:
    df = _load()
    c = candidates(df)
    c.to_csv(T / "best_field_version.csv", index=False)
    win = c[c.eligible].iloc[0]
    cols = ["model", "features", "output", "eligible", "v2_passes_rule", "mean_rank"]
    lines = [
        "# Best field version (ADR-0025 rule)\n",
        "| " + " | ".join(cols) + " |",
        "|" + "---|" * len(cols),
    ]
    for r in c.itertuples(index=False):
        d = r._asdict()
        lines.append(
            "| "
            + " | ".join(
                f"{d[k]:.2f}" if isinstance(d[k], float) and np.isfinite(d[k]) else str(d[k])
                for k in cols
            )
            + " |"
        )
    lines += [
        f"\n**Winner: {win.model}, {win.features} features, {win.output} outputs** "
        f"(mean rank {win.mean_rank:.2f}).\n",
        "\n## Winner vs deployed (iTransformer, abs, raw)\n",
        *vs_deployed(df, win),
    ]
    (T / "best_field_version.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
