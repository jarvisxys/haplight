"""
D04: how much does the signal-state model change S1/S2 outcomes?

The env sets every link of the chosen phase to priority 'G' (default,
`preserve_link_states=False`). The nets' own programs give permissive turns
'g' (they yield to opposing priority traffic) and some benchmark nets keep
always-allowed links as 's'. This runs the same episodes with both settings
and records travel time, queue, insertion backlog (gridlock), SUMO
collisions and emergency stops, so the effect of the modelling choice can
be judged before any decision.

Read-only diagnostic; one fresh process per episode.

    python -m scripts.link_state_check --out results/D04 --workers 2
"""
from __future__ import annotations

import argparse
import csv
import json
import multiprocessing as mp
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

NETS = {"s1": "nets/arterial5", "s2": "nets/grid4x4"}
CONTROLLERS = ["FixedTime", "MaxPressure", "GreedyHAP"]


def episode_job(scenario: str, controller: str, seed: int, preserve: bool, eta: float, cfg: dict) -> dict:
    import pyarrow  # noqa: F401  (before libsumo)

    from src import metrics
    from src.controllers import FixedTime, GreedyHAP, MaxPressure
    from src.env import HAPLightEnv
    from src.hap import Fleet

    net_dir = str(ROOT / NETS[scenario])
    fleet = Fleet.from_config(cfg)
    env = HAPLightEnv(net_dir, cfg, fleet, seed=seed, eta=eta, estimator="count",
                      preserve_link_states=preserve)
    collisions = emergency = 0
    try:
        ctrl = {"FixedTime": lambda: FixedTime(env, cfg, fleet, net_dir=net_dir),
                "MaxPressure": lambda: MaxPressure(env),
                "GreedyHAP": lambda: GreedyHAP(env)}[controller]()
        obs = env.reset()
        ctrl.reset()
        info = env.info
        sim = env._traci.simulation
        truncated = False
        while not truncated:
            obs, _, truncated, info = env.step(ctrl.act(obs, info))
            collisions += sim.getCollidingVehiclesNumber()
            emergency += sim.getEmergencyStoppingVehiclesNumber()
        m = metrics.compute(env.completed_trips(), env.true_queue_history(), fleet, cfg,
                            env.gmax_activation_rate(), queue_veh_history=env.true_queue_veh_history())
        pending = env.pending_count()
        in_net = env._traci.vehicle.getIDCount()
    finally:
        env.close()
    return {"scenario": scenario, "controller": controller, "seed": seed, "eta": eta,
            "preserve_link_states": preserve, "att": m["att"], "aql": m["aql"],
            "aql_veh": m["aql_veh"], "tp": m["tp"], "trips": len(env.completed_trips()),
            "pending_end": pending, "in_network_end": in_net, "gridlock": float(pending > 0),
            "collisions_per_step_sum": collisions, "emergency_stops_sum": emergency}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--scenarios", nargs="+", default=list(NETS))
    ap.add_argument("--controllers", nargs="+", default=CONTROLLERS)
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--etas", type=float, nargs="+", default=[0.0])
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / args.config).read_text())
    jobs = [(sc, c, s, pr, eta, cfg) for sc in args.scenarios for c in args.controllers
            for s in args.seeds for pr in (False, True) for eta in args.etas]
    ctx = mp.get_context("spawn")
    n_workers = max(1, min(args.workers, len(jobs)))
    with ctx.Pool(processes=n_workers, maxtasksperchild=1) as pool:
        rows = pool.starmap(episode_job, jobs, chunksize=1)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "episodes.csv").open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, check=False,
                         capture_output=True, text=True).stdout.strip()
    (out / "manifest.json").write_text(json.dumps({"rev": rev, "jobs": len(jobs)}, indent=2))
    for r in rows:
        print(f"{r['scenario']} {r['controller']:<11} seed={r['seed']} preserve={r['preserve_link_states']!s:<5} "
              f"att={r['att']:.1f} aql_veh={r['aql_veh']:.1f} tp={r['tp']:.0f} pending={r['pending_end']} "
              f"coll={r['collisions_per_step_sum']} emerg={r['emergency_stops_sum']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
