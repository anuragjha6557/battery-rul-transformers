"""ADR-0028: equal-budget tuning of field iTransformers (per task) and the joint model.

ADR-0006 protocol with field-relative inputs: Toyota train cells, inner grouped 5-fold (seed 0),
training origins thinned by 4, 50 TPE trials, Hyperband pruning, 4 workers. Data come from the
runner's own pipeline (``runner.fold_data``, cleaning and ``field_rel`` features as in the
``field_rel_toyota`` recipe), one FoldPlan per inner fold.

Studies: ``field_itransformer__{soh,forecast,rul}`` (ADR-0006 objectives) and
``field_joint_itransformer__joint`` (mean of task metric / best per-task study value).
Writes ``configs/tuned/field_<study>.yaml``.

Usage: uv run python scripts/tune_field.py --task soh   (then forecast, rul, joint)
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))

JOURNAL = Path("optuna/field_journal.log")
N_FOLDS, STRIDE, N_TRIALS, N_JOBS = 5, 4, 50, 4
LOOKBACKS = [32, 64, 128]
LAMBDAS = [0.0, 0.03, 0.1, 0.3, 1.0]
TASKS = ("soh", "forecast", "rul")


def study_name(task: str) -> str:
    return "field_joint_itransformer__joint" if task == "joint" else f"field_itransformer__{task}"


def search_space() -> dict[str, Any]:
    from battery_rul.train.tune import load_model_config

    cfg = load_model_config("itransformer")
    search = {**cfg["search"], "lookback": {"type": "categorical", "choices": LOOKBACKS}}
    return {"defaults": cfg["params"], "search": search}


class Data:
    """Per-process cache: (fold, lookback, task) -> (train thinned, val)."""

    def __init__(self) -> None:
        from battery_rul.splits.toyota import grouped_kfold, official_split
        from battery_rul.train.config import load_experiment
        from battery_rul.train.runner import PROCESSED_DIR, FoldPlan, dataset_ctx

        cfg = load_experiment("field_rel_toyota")
        self.cfg = replace(cfg, models=[], eval_origins=["all"])
        self.pdir = str(PROCESSED_DIR)
        self.ctx = dataset_ctx("toyota", self.pdir, cfg.theta)
        train = official_split(self.ctx.cells)["train"]
        self.plans = [
            FoldPlan(f"tune{i}", tuple(tr), (("val", tuple(va)),), ())
            for i, (tr, va) in enumerate(grouped_kfold(train, k=N_FOLDS, seed=0))
        ]
        self._c: dict[tuple[int, int, str], Any] = {}

    def get(self, fold: int, lb: int, task: str) -> Any:
        from battery_rul.models.joint_itransformer import joint_samples
        from battery_rul.tasks.samples import thin_origins
        from battery_rul.train.runner import fold_data

        key = (fold, lb, task)
        if key not in self._c:
            plan = self.plans[fold]
            fds = {
                t: fold_data(self.ctx, plan, self.cfg, "toyota", t, lb, self.pdir)
                for t in (TASKS if task == "joint" else (task,))
            }
            if task == "joint":
                tr = joint_samples(*(fds[t].train for t in TASKS))
                va = joint_samples(*(fds[t].tests[("val", "all")] for t in TASKS))
            else:
                tr, va = fds[task].train, fds[task].tests[("val", "all")]
            self._c[key] = (thin_origins(tr, STRIDE), va)
        return self._c[key]


def joint_metric(va: Any, pred: Any, refs: dict[str, float]) -> tuple[float, dict[str, float]]:
    from battery_rul.models.joint_itransformer import split_prediction, task_view
    from battery_rul.train.tune import primary_metric

    parts = split_prediction(pred, len(va.horizons) - 2)
    m = {t: primary_metric(t, task_view(va, t), parts[t].point) for t in TASKS}
    return float(np.mean([m[t] / refs[t] for t in TASKS])), m


def objective_factory(task: str, refs: dict[str, float] | None):  # type: ignore[no-untyped-def]
    import optuna

    from battery_rul.models.registry import make_model
    from battery_rul.train.tune import primary_metric, suggest
    from battery_rul.utils import resolve_device, seed_everything

    sp, data = search_space(), Data()
    name = "joint_itransformer" if task == "joint" else "itransformer"

    def objective(trial: optuna.Trial) -> float:
        params = {**sp["defaults"], **suggest(trial, sp["search"])}
        if task == "joint":
            params["consistency"] = trial.suggest_categorical("consistency", LAMBDAS)
        lb = int(params.pop("lookback"))
        params["device"] = resolve_device("auto")
        scores, per = [], []
        for fold in range(N_FOLDS):
            tr, va = data.get(fold, lb, task)

            def cb(epoch: int, v: float, fold: int = fold) -> None:
                trial.report(v, fold * 300 + epoch)
                if trial.should_prune():
                    raise optuna.TrialPruned()

            seed_everything(0)
            model = make_model(name, **params, epoch_callback=cb)
            model.fit(tr, va)
            pred = model.predict(va)
            if task == "joint":
                assert refs is not None
                v, m = joint_metric(va, pred, refs)
                per.append(m)
            else:
                v = primary_metric(task, va, pred.point)
            if not np.isfinite(v):
                raise optuna.TrialPruned("non-finite metric")
            scores.append(v)
        if per:
            trial.set_user_attr(
                "task_metrics", {t: float(np.mean([p[t] for p in per])) for t in TASKS}
            )
        return float(np.mean(scores))

    return objective


def _storage() -> Any:
    from optuna.storages import JournalStorage
    from optuna.storages.journal import JournalFileBackend

    return JournalStorage(JournalFileBackend(str(JOURNAL.resolve())))


def worker(task: str, n: int, seed: int, refs: dict[str, float] | None) -> int:
    import optuna

    from battery_rul.train.tune import make_pruner

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.load_study(
        study_name=study_name(task),
        storage=_storage(),
        sampler=optuna.samplers.TPESampler(seed=seed, constant_liar=True),
        pruner=make_pruner(),
    )
    study.optimize(objective_factory(task, refs), n_trials=n)
    return n


def refs_from_studies() -> dict[str, float]:
    out = {}
    for t in TASKS:
        p = Path(f"configs/tuned/{study_name(t)}.yaml")
        if not p.exists():
            raise FileNotFoundError(f"{p}: run the per-task studies first (ADR-0028)")
        out[t] = float(yaml.safe_load(p.read_text())["best_value"])
    return out


def main() -> None:
    import optuna

    from battery_rul.train.tune import make_pruner

    ap = argparse.ArgumentParser()
    ap.add_argument("--task", required=True, choices=[*TASKS, "joint"])
    ap.add_argument("--n-trials", type=int, default=N_TRIALS)
    ap.add_argument("--n-jobs", type=int, default=N_JOBS)
    args = ap.parse_args()
    refs = refs_from_studies() if args.task == "joint" else None
    JOURNAL.parent.mkdir(parents=True, exist_ok=True)
    sname = study_name(args.task)
    study = optuna.create_study(
        study_name=sname,
        storage=_storage(),
        sampler=optuna.samplers.TPESampler(seed=0),
        pruner=make_pruner(),
        load_if_exists=True,
    )
    done = len(study.trials)
    todo = max(0, args.n_trials - done)
    jobs = max(1, min(args.n_jobs, todo or 1))
    shares = [todo // jobs + (1 if i < todo % jobs else 0) for i in range(jobs)]
    t0 = time.perf_counter()
    if todo:
        with ProcessPoolExecutor(max_workers=jobs, mp_context=mp.get_context("spawn")) as ex:
            futs = [
                ex.submit(worker, args.task, s, done + i, refs) for i, s in enumerate(shares) if s
            ]
            for f in futs:
                f.result()
    study = optuna.load_study(study_name=sname, storage=_storage())
    states = [t.state.name for t in study.trials]
    best = study.best_trial
    sp = search_space()
    params = {**sp["defaults"], **best.params}
    out = {
        "name": "joint_itransformer" if args.task == "joint" else "itransformer",
        "task": args.task,
        "params": params,
        "tuned_from": f"optuna:{sname}#{best.number}",
        "best_value": float(best.value),
        "n_trials": len(states),
        "n_complete": states.count("COMPLETE"),
        "n_pruned": states.count("PRUNED"),
        "wall_seconds": round(time.perf_counter() - t0),
        **({"refs": refs, "task_metrics": best.user_attrs.get("task_metrics")} if refs else {}),
    }
    path = Path(f"configs/tuned/{sname}.yaml")
    path.write_text(yaml.safe_dump(out, sort_keys=False))
    print(json.dumps(out, indent=1, default=str))


if __name__ == "__main__":
    main()
