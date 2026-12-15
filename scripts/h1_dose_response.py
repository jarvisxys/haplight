"""
E2 (H1 dose-response): does the HAP-over-MP advantage grow with composition
dispersion, and vanish at zero dispersion? Pre-registration and decision rule:
experiments/E02_h1_dose_response/prereg.md; analysis.py there applies it.

Builds one S2 network per dispersion level (scripts/build_nets.py, nominal
demand scale) under --out, then runs every (level, eta, seed, controller)
episode in its own fresh process with the count estimator, so at eta = 0 each
controller sees exact queues and the only difference between GreedyHAP and
MaxPressure is the weighting.

Usage
-----
  uv run python -m scripts.h1_dose_response --workers 6 --out results/E02
"""
from __future__ import annotations

import argparse
import csv
import json
import multiprocessing as mp
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.config import provenance

LEVELS = [0.0, 0.25, 0.5, 0.75, 1.0]
CONTROLLERS = ["MaxPressure", "GreedyHAP", "FixedTime"]
SEEDS = list(range(8000, 8020))
ETAS = [0.0, 0.6]
NET_NAME = "grid4x4"


def level_dir(out: Path, d: float) -> Path:
    return out / "nets" / f"d{d:.2f}"


def build_level(out: Path, d: float, config: Path) -> Path:
    """S2 at dispersion d, nominal scale, in out/nets/d{d}/grid4x4."""
    base = level_dir(out, d)
    net_dir = base / NET_NAME
    if (net_dir / f"{NET_NAME}.sumocfg").exists() and (net_dir / "movement_demand.json").exists():
        return net_dir
    if base.exists():
        shutil.rmtree(base)
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "build_nets.py"), "--config", str(config),
         "--scenario", "s2", "--composition-dispersion", str(d), "--out", str(base)],
        check=True, cwd=ROOT,
    )
    return net_dir


def episode_job(d: float, net_dir: str, controller: str, seed: int, eta: float, cfg: dict) -> dict:
    from src import metrics
    from src.controllers import FixedTime, GreedyHAP, MaxPressure, storage_reference
    from src.env import HAPLightEnv
    from src.hap import Fleet

    fleet = Fleet.from_config(cfg)
    env = HAPLightEnv(net_dir, cfg, fleet, seed=seed, eta=eta, estimator="count")
    try:
        if controller == "FixedTime":
            ctrl = FixedTime(env, cfg, fleet, net_dir=net_dir)
        elif controller == "MaxPressure":
            ctrl = MaxPressure(env)
        elif controller == "GreedyHAP":
            ctrl = GreedyHAP(env)
        else:
            raise ValueError(controller)
        obs = env.reset()
        ctrl.reset()
        info = env.info
        per_movement = []
        truncated = False
        while not truncated:
            obs, _, truncated, info = env.step(ctrl.act(obs, info))
            per_movement.append({i: dict(q) for i, q in info["true_queues"].items()})
        m = metrics.compute(
            env.completed_trips(), env.true_queue_history(), fleet, cfg,
            env.gmax_activation_rate(), queue_veh_history=env.true_queue_veh_history(),
        )
        sp = metrics.spillback_stats(per_movement, storage_reference(env), env.dt)
        gridlock = 1.0 if env.pending_count() > 0 else 0.0
    finally:
        env.close()
    return {
        "dispersion": d, "controller": controller, "seed": seed, "eta": eta,
        "att": m["att"], "aql": m["aql"], "aql_veh": m["aql_veh"], "tp": m["tp"],
        "pwd": m["pwd"], "gridlock": gridlock,
        "upstream_blocked_s": sp["upstream_blocked_s"],
        "spillback_events": sp["spillback_events"],
        "frac_steps_over_0_9": sp["frac_steps_any_over_threshold"],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--levels", type=float, nargs="+", default=LEVELS)
    ap.add_argument("--controllers", nargs="+", choices=CONTROLLERS, default=CONTROLLERS)
    ap.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    ap.add_argument("--etas", type=float, nargs="+", default=ETAS)
    ap.add_argument("--episode-length", type=float, default=None, help="override (smoke tests only)")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    out = Path(args.out).resolve()
    config = (ROOT / args.config).resolve()
    cfg = yaml.safe_load(config.read_text())
    if args.episode_length:
        cfg["demand"]["episode_length_s"] = args.episode_length
    nets = {d: build_level(out, d, config) for d in args.levels}

    jobs = [(d, str(nets[d]), c, s, eta, cfg) for eta in args.etas for d in args.levels
            for s in args.seeds for c in args.controllers]
    ctx = mp.get_context("spawn")
    n_workers = max(1, min(args.workers, len(jobs)))
    with ctx.Pool(processes=n_workers, maxtasksperchild=1) as pool:
        rows = pool.starmap(episode_job, jobs, chunksize=1)

    out.mkdir(parents=True, exist_ok=True)
    with (out / "episodes.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, check=False,
                         capture_output=True, text=True).stdout.strip()
    (out / "manifest.json").write_text(json.dumps(
        {"rev": rev, "argv": sys.argv[1:], "n_episodes": len(rows),
         "episode_length_s": cfg["demand"]["episode_length_s"], **provenance(config)}, indent=2))
    print(f"wrote {len(rows)} episodes to {out / 'episodes.csv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
