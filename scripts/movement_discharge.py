"""
Diagnostic D03: in-network saturation flow per movement.

Decision 0005 set mu_m = per_metre_width x (width of the lanes movement m may
use), with per_metre_width from C2 (a 3-lane, all-through approach). With it,
greedy HAP got slower on S1 (E0b), where turns are served from single lanes
shared with the through movement. This measures what each movement actually
discharges in the network while it has green and a standing queue, so mu_m
can be compared with the width formula. It changes nothing.

A window is one decision interval (signal.decision_interval_s) in which the
intersection keeps its phase, the phase has been green for at least one
interval already (start-up lost time excluded), and the movement is in the
phase with at least --min-queue stopped vehicles of its own (same in-edge,
same next edge, within the catchment) at the start. Discharge = weighted
(fleet.rho) vehicles of that movement that left the in-edge during the window
onto the junction or the out-edge, divided by the window length.

Usage
-----
  uv run python -m scripts.movement_discharge --workers 6
  uv run python -m scripts.movement_discharge --scenarios s1 s2 --seeds 6000 6001 6002 6003 6004 \\
      --drivers GreedyHAP MaxPressure --vc 1.05 --workers 20 --out results/diagnostics/movement_discharge
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow  # noqa: F401  # before libsumo on Windows (CLAUDE.md)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.storage_occupancy import SCENARIO, _revision, build_level
from src.config import load_config, provenance
from src.controllers import GreedyHAP, MaxPressure
from src.env import HAPLightEnv
from src.hap import Fleet


def _own_vehicles(traci, in_edge: str, out_edge: str, stop_speed: float, catch: float):
    """IDs of vehicles on in_edge whose next route edge is out_edge, and how
    many of them are stopped within the catchment."""
    ids, n_stopped = [], 0
    for v in traci.edge.getLastStepVehicleIDs(in_edge):
        route, k = traci.vehicle.getRoute(v), traci.vehicle.getRouteIndex(v)
        if k + 1 < len(route) and route[k + 1] == out_edge:
            ids.append(v)
            lane = traci.vehicle.getLaneID(v)
            dist = traci.lane.getLength(lane) - traci.vehicle.getLanePosition(v)
            if traci.vehicle.getSpeed(v) < stop_speed and dist <= catch:
                n_stopped += 1
    return ids, n_stopped


def run_episode(scenario: str, net_dir: str, seed: int, driver: str, cfg: dict, min_queue: int) -> list[dict]:
    fleet = Fleet.from_config(cfg)
    env = HAPLightEnv(net_dir, cfg, fleet, seed=seed, eta=0.0, estimator="area")
    stop_speed = float(cfg["hap"]["stop_speed_threshold_ms"])
    catch = float(cfg["hap"]["catchment_length_m"])
    dt = float(cfg["signal"]["decision_interval_s"])
    rows: list[dict] = []
    try:
        obs = env.reset()
        info = env.info
        ctrl = GreedyHAP(env) if driver == "GreedyHAP" else MaxPressure(env)
        ctrl.reset()
        traci = env._traci
        lanes = env._lane_sets
        truncated = False
        while not truncated:
            actions = ctrl.act(obs, info)
            watch = {}
            for i in env.intersections:
                cur = info["current_phase"][i]
                if actions[i] != cur or info["green_elapsed"][i] < dt:
                    continue
                for mv in env.phases[i][cur]:
                    in_edge, out_edge = mv.split("->")
                    ids, n_stopped = _own_vehicles(traci, in_edge, out_edge, stop_speed, catch)
                    if n_stopped >= min_queue:
                        w = {v: fleet.rho[env._class_of_vtype(traci.vehicle.getTypeID(v))] for v in ids}
                        watch[(i, mv)] = (w, in_edge, cur)
            obs, _, truncated, info = env.step(actions)
            alive = set(traci.vehicle.getIDList())
            for (i, mv), (w, in_edge, cur) in watch.items():
                if info["current_phase"][i] != cur:  # forced switch (g_max): window had clearance
                    continue
                gone = 0.0
                n_gone = 0
                for v, rho in w.items():
                    if v not in alive or traci.vehicle.getRoadID(v) != in_edge:
                        gone += rho
                        n_gone += 1
                rows.append({"scenario": scenario, "seed": seed, "driver": driver, "intersection": i,
                             "movement": mv, "n_lanes": len(lanes[i][mv]), "mu_model": env.mu[i][mv],
                             "weighted_rate": gone / dt, "veh_rate": n_gone / dt})
    finally:
        env.close()
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--override", action="append", default=[], metavar="YAML")
    ap.add_argument("--scenarios", nargs="+", choices=sorted(SCENARIO), default=["s1", "s2"])
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(6000, 6005)))
    ap.add_argument("--drivers", nargs="+", choices=["GreedyHAP", "MaxPressure"], default=["GreedyHAP", "MaxPressure"])
    ap.add_argument("--vc", type=float, default=1.05, help="demand level (saturated approaches give more windows)")
    ap.add_argument("--min-queue", type=int, default=4)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    cfg_path = ROOT / args.config
    cfg = load_config(cfg_path, args.override)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    nets = {sc: str(build_level(sc, args.vc, cfg, out / "nets")[0]) for sc in args.scenarios}
    jobs = [(sc, nets[sc], seed, d, cfg, args.min_queue) for sc in args.scenarios for seed in args.seeds
            for d in args.drivers]
    ctx = mp.get_context("spawn")
    n_workers = min(args.workers, len(jobs))
    with ctx.Pool(processes=n_workers, maxtasksperchild=1) as pool:
        results = pool.starmap(run_episode, jobs, chunksize=1)
    df = pd.DataFrame([r for rows in results for r in rows])
    df.to_parquet(out / "windows.parquet", index=False)
    summary = (df.groupby(["scenario", "n_lanes", "mu_model"])
                 .agg(windows=("weighted_rate", "size"), rate_median=("weighted_rate", "median"),
                      rate_mean=("weighted_rate", "mean"), rate_p90=("weighted_rate", lambda x: np.percentile(x, 90)),
                      veh_rate_mean=("veh_rate", "mean"))
                 .reset_index())
    summary.to_csv(out / "summary.csv", index=False)
    (out / "manifest.json").write_text(json.dumps({
        "script": "scripts/movement_discharge.py", "revision": _revision(), "args": vars(args),
        "provenance": provenance(cfg_path, args.override)}, indent=2))
    print(summary.round(3).to_string())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
