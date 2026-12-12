"""ADR-0027 adoption rule: joint model (raw, no post-processing) vs option 2 (iTr-rel + V2).

Inputs (per cell and seed, from scripts/field_coherence.py):
* joint: ``reports/tables/field_joint.csv`` (``*_raw`` columns);
* option 2: ``reports/tables/field_coherence_v2_rel.csv``, model itransformer (``*_coh`` columns);
* live recipe, for context: ``field_coherence_v2_abs.csv``, itransformer ``*_raw``.

Writes reports/tables/joint_vs_option2.md.
Usage: uv run python scripts/compare_joint.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from battery_rul.eval.stats import cluster_bootstrap_ci

T = Path("reports/tables")
KEYS = ["dataset", "split", "fold", "seed", "cell"]
METRICS = ("rmse_a", "rmse_f", "mae_r", "gap", "jit_r", "cov_a", "cov_f", "cov_r")


def load(path: Path, model: str, suffix: str) -> pd.DataFrame:
    d = pd.read_csv(path)
    d = d[(d.model == model) & d.seed.isin([0, 1, 2])]
    d["fold"] = d["fold"].astype(str)
    return d[KEYS + [f"{m}_{suffix}" for m in METRICS]].rename(
        columns={f"{m}_{suffix}": m for m in METRICS}
    )


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--joint", default="field_joint")  # ADR-0028: field_joint_tuned
    ap.add_argument("--option2", default="field_coherence_v2_rel")  # ADR-0028: ..._rel_tuned
    ap.add_argument("--out", default="joint_vs_option2")
    ap.add_argument(
        "--title", default="ADR-0027: joint model (raw) vs option 2 (iTransformer-rel + V2)"
    )
    args = ap.parse_args()
    j = load(T / f"{args.joint}.csv", "joint_itransformer", "raw")
    o = load(T / f"{args.option2}.csv", "itransformer", "coh")
    o_old = load(T / "field_coherence_v2_rel.csv", "itransformer", "coh")
    live = load(T / "field_coherence_v2_abs.csv", "itransformer", "raw")
    p = j.merge(o, on=KEYS, suffixes=("_j", "_o"))
    out = [f"# {args.title}\n", "Columns: live / option 2 (lab-tuned) / option 2 / joint.\n"]
    summ = []
    for (ds, sp), g in p.groupby(["dataset", "split"]):
        lv = live[(live.dataset == ds) & (live.split == sp)]
        ol = o_old[(o_old.dataset == ds) & (o_old.split == sp)]
        summ.append(
            {
                "dataset": ds,
                "split": sp,
                "n": len(g),
                **{
                    m: f"{lv[m].mean():.3f} / {ol[m].mean():.3f} / {g[m + '_o'].mean():.3f}"
                    f" / {g[m + '_j'].mean():.3f}"
                    for m in METRICS
                },
            }
        )
    out.append(pd.DataFrame(summ).set_index(["dataset", "split"]).T.to_markdown())
    out += ["\n## Adoption rule\n", "| condition | split | result | pass |", "|---|---|---|---|"]
    ok_all = True
    for (ds, sp), g in p.groupby(["dataset", "split"]):
        tag = f"{ds} {sp}"

        def add(c: str, r: str, ok: bool, tag: str = tag) -> None:
            nonlocal ok_all
            ok_all &= bool(ok)
            out.append(f"| {c} | {tag} | {r} | {'yes' if ok else '**no**'} |")

        for k, name in (("rmse_a", "F-A RMSE"), ("rmse_f", "F-B h50 RMSE"), ("mae_r", "RUL MAE")):
            a, b = g[f"{k}_o"].mean(), g[f"{k}_j"].mean()
            if ds == "toyota":
                by = {
                    c: (x[f"{k}_j"] - x[f"{k}_o"]).dropna().to_numpy() for c, x in g.groupby("cell")
                }
                ci = cluster_bootstrap_ci({c: v for c, v in by.items() if len(v)}, n_boot=4000)
                add(
                    f"1 {name} not worse",
                    f"{a:.3f} → {b:.3f}, Δ CI [{ci.lo:+.3f}, {ci.hi:+.3f}]",
                    ci.lo <= 0,
                )
            else:
                add(
                    f"1 {name} ≤ +5 %",
                    f"{a:.3f} → {b:.3f} ({(b / a - 1) * 100:+.1f} %)",
                    b <= 1.05 * a,
                )
        a, b = g.gap_o.mean(), g.gap_j.mean()
        add("2 gap ≤ option 2", f"{a:.3f} → {b:.3f}", b <= a)
        a, b = g.jit_r_o.mean(), g.jit_r_j.mean()
        add("3 RUL jitter ≤ 1.2 x option 2", f"{a:.2f} → {b:.2f}", b <= 1.2 * a)
        for k, name in (("cov_a", "F-A"), ("cov_f", "F-B h50"), ("cov_r", "RUL")):
            a, b = g[f"{k}_o"].mean(), g[f"{k}_j"].mean()
            if 0.85 <= a <= 0.95:
                add(f"4 {name} coverage in 0.90 ± 0.05", f"{a:.3f} → {b:.3f}", 0.85 <= b <= 0.95)
    out.append(
        f"\n**Verdict: {'ADOPT' if ok_all else 'NOT ADOPTED'}** (all conditions must pass).\n"
    )
    md = "\n".join(out)
    (T / f"{args.out}.md").write_text(md)
    print(md)


if __name__ == "__main__":
    main()
