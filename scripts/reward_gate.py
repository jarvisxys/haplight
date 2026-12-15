"""
G01 reward gate (plan fidelity gate before E1). Does the training reward rank
controllers the way the paper's metrics do?

Each episode drives one controller and scores every reward form in
src.env.REWARD_FORMS on the same trajectory, so the forms are compared on
identical runs. The return follows scripts/train.py: the per-intersection sum
over the episode, averaged over intersections. The pre-registered rule is in
experiments/G01_reward_gate/prereg.md; experiments/G01_reward_gate/analysis.py
applies it. Every episode runs in its own fresh process.

Usage
-----
  uv run python -m scripts.reward_gate --workers 6 --out results/G01/episodes.csv
"""
from __future__ import annotations

import argparse
import csv
import json
import multiprocessing as mp
import subprocess
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import provenance

SCENARIO_NET = {"s1": "arterial5", "s2": "grid4x4"}
CONTROLLERS = [
    "FixedTime", "SOTL", "MaxPressure", "EfficientMP", "AdvancedMP",
    "GreedyHAP", "GreedyHAP-SA", "Random", "Random-CAS",
]
SEEDS = [7000, 7001, 7002, 7003, 7004]
ETAS = [0.0, 0.6]


def _build(name: str, env, cfg: dict, net_dir: str, seed: int):
    from src.cas import CertifiedActionSet
    from src.controllers import (
        SOTL,
        AdvancedMP,
        EfficientMP,
        FixedTime,
        GreedyHAP,
        MaxPressure,
    )
    from src.hap import Fleet

    if name == "FixedTime":
        return FixedTime(env, cfg, Fleet.from_config(cfg), net_dir=net_dir)
    if name == "SOTL":
        return SOTL(env, cfg)
    if name == "MaxPressure":
        return MaxPressure(env)
    if name == "EfficientMP":
        return EfficientMP(env)
    if name == "AdvancedMP":
        return AdvancedMP(env)
    if name == "GreedyHAP":
        return GreedyHAP(env)
    if name == "GreedyHAP-SA":
        return GreedyHAP(env, storage_aware=True)
    if name in ("Random", "Random-CAS"):
        cas = CertifiedActionSet.from_config(env, cfg) if name == "Random-CAS" else None
        return _RandomPolicy(env, seed, cas)
    raise ValueError(f"unknown controller {name!r}")


class _RandomPolicy:
    """Uniform over the legal phases, or over the certified set when `cas` is
    given (the weakest policy the CAS still certifies)."""

    def __init__(self, env, seed: int, cas=None):
        self.env = env
        self.seed = seed
        self.cas = cas
        self.rng = None

    def reset(self) -> None:
        self.rng = np.random.default_rng(self.seed)

    def act(self, obs, info) -> dict:
        masks = self.cas.masks(info) if self.cas is not None else info["action_masks"]
        return {i: int(self.rng.choice(np.flatnonzero(masks[i]))) for i in self.env.intersections}


def episode_job(scenario: str, controller: str, seed: int, eta: float, cfg: dict) -> dict:
    from src import metrics
    from src.env import REWARD_FORMS, HAPLightEnv
    from src.hap import Fleet

    net_dir = str(ROOT / "nets" / SCENARIO_NET[scenario])
    fleet = Fleet.from_config(cfg)
    env = HAPLightEnv(net_dir, cfg, fleet, seed=seed, eta=eta, estimator="area")
    try:
        ctrl = _build(controller, env, cfg, net_dir, seed)
        obs = env.reset()
        ctrl.reset()
        info = env.info
        totals = {f: {i: 0.0 for i in env.intersections} for f in REWARD_FORMS}
        n_switch = n_steps = 0
        truncated = False
        while not truncated:
            obs, reward, truncated, info = env.step(ctrl.act(obs, info))
            for f in REWARD_FORMS:
                r = env._compute_reward(info, env._last_switching, form=f)
                for i in env.intersections:
                    totals[f][i] += r[i]
                if f == env.reward_form:
                    # Self-check: the form the env trains on must match its own reward.
                    for i in env.intersections:
                        assert abs(r[i] - reward[i]) < 1e-9, (f, i, r[i], reward[i])
            n_switch += sum(env._last_switching.values())
            n_steps += 1
        m = metrics.compute(
            env.completed_trips(), env.true_queue_history(), fleet, cfg,
            env.gmax_activation_rate(), queue_veh_history=env.true_queue_veh_history(),
        )
        gridlock = 1.0 if env.pending_count() > 0 else 0.0
        n_int = len(env.intersections)
    finally:
        env.close()
    row = {
        "scenario": scenario, "controller": controller, "seed": seed, "eta": eta,
        "att": m["att"], "aql": m["aql"], "aql_veh": m["aql_veh"], "tp": m["tp"],
        "gridlock": gridlock, "n_steps": n_steps,
        "switch_rate": n_switch / max(1, n_steps * n_int),
    }
    for f in REWARD_FORMS:
        row[f"ret_{f}"] = float(np.mean(list(totals[f].values())))
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--scenarios", nargs="+", choices=sorted(SCENARIO_NET), default=["s2", "s1"])
    ap.add_argument("--controllers", nargs="+", choices=CONTROLLERS, default=CONTROLLERS)
    ap.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    ap.add_argument("--etas", type=float, nargs="+", default=ETAS)
    ap.add_argument("--episode-length", type=float, default=None, help="override (smoke tests only)")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / args.config).read_text())
    if args.episode_length:
        cfg["demand"]["episode_length_s"] = args.episode_length
    jobs = [(sc, c, sd, eta, cfg) for sc in args.scenarios for eta in args.etas
            for sd in args.seeds for c in args.controllers]
    ctx = mp.get_context("spawn")
    # --out is the episodes CSV file; check it before spending the episodes.
    out = Path(args.out)
    if out.is_dir() or out.suffix != ".csv":
        raise SystemExit(f"--out must be a .csv file path, got {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    n_workers = max(1, min(args.workers, len(jobs)))
    with ctx.Pool(processes=n_workers, maxtasksperchild=1) as pool:
        rows = pool.starmap(episode_job, jobs, chunksize=1)

    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, check=False,
                         capture_output=True, text=True).stdout.strip()
    manifest = {"rev": rev, "argv": sys.argv[1:], "n_episodes": len(rows),
                "episode_length_s": cfg["demand"]["episode_length_s"],
                **provenance(ROOT / args.config)}
    out.with_name("manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"wrote {len(rows)} episodes to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
