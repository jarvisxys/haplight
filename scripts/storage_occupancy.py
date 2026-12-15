"""
Diagnostic D02 (E0): the scale of sensed storage occupancy, for re-defining the
storage-aware threshold theta (decision 0004).

Decision 0001 found the storage barrier never engages: sensed occupancy x_hat /
env.storage peaks at 0.31 (S1) and 0.50 (S2), below 1 - theta = 0.85. Likely
cause: x_hat and the true queues only count vehicles within
hap.catchment_length_m (200 m) of the stop line, while env.storage is the whole
edge (300-400 m) at perfect packing. This script records, for full episodes at
v/c 0.85 / 0.95 / 1.05, every movement's sensed and true queue together with
its storage, edge length and catchment-visible share, so the occupancy scale
and the barrier's activation rate for any theta can be computed afterwards.

Demand levels are built with scripts/build_nets.py (the generator of the
production nets) at scale = scale_nominal * vc / 0.85, into <out>/nets/, with
the production nets/<scenario>/a_bar_per_movement.json copied in. The v/c 0.85
build is checked byte-for-byte against the production route file.

Drivers (who chooses the executed action; recording is identical): GreedyHAP
(plain), MaxPressure, FixedTime (Webster on the level's true demand).

Usage
-----
  uv run python -m scripts.storage_occupancy --workers 6
  uv run python -m scripts.storage_occupancy --scenarios s1 s2 --seeds 6000 6001 6002 6003 6004 \\
      --vcs 0.85 0.95 1.05 --workers 60 --out results/diagnostics/storage_occupancy

Outputs: <out>/samples.parquet (one row per decision and movement),
<out>/movements.parquet (static per-movement table), <out>/episodes.csv
(per-episode metrics and gridlock), <out>/manifest.json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import multiprocessing as mp
import platform
import shutil
import subprocess
import sys
import time
from importlib import metadata
from pathlib import Path

import numpy as np
import pandas as pd
import psutil
import pyarrow  # noqa: F401  # must be imported before libsumo on Windows (CLAUDE.md)
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import metrics
from src.controllers import FixedTime, GreedyHAP, MaxPressure
from src.env import HAPLightEnv
from src.config import load_config, provenance
from src.hap import Fleet

SCENARIO = {"s1": ("s1_arterial", "arterial5"), "s2": ("s2_grid", "grid4x4")}
DRIVERS = ["GreedyHAP", "MaxPressure", "FixedTime"]
PACKAGES = ["eclipse-sumo", "libsumo", "numpy", "pandas", "pyarrow"]


def build_level(scenario: str, vc: float, cfg: dict, out_nets: Path) -> tuple[Path, float]:
    """Net directory for one (scenario, v/c) via scripts/build_nets.py."""
    key, name = SCENARIO[scenario]
    scale = float(cfg["demand"]["scale_nominal"][key]) * vc / 0.85
    dest = out_nets / f"{scenario}_vc{vc:.2f}"
    if not (dest / name / f"{name}.sumocfg").exists():
        cmd = [sys.executable, "-m", "scripts.build_nets", "--scenario", scenario, "--out", str(dest),
               "--demand-scale", f"{scale:.6f}"]
        subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True)
        shutil.copy(ROOT / "nets" / name / "a_bar_per_movement.json", dest / name / "a_bar_per_movement.json")
    return dest / name, scale


def run_episode(scenario: str, vc: float, net_dir: str, seed: int, driver: str, cfg: dict) -> dict:
    fleet = Fleet.from_config(cfg)
    env = HAPLightEnv(net_dir, cfg, fleet, seed=seed, eta=0.0, estimator="area")
    catch = float(cfg["hap"]["catchment_length_m"])
    try:
        obs = env.reset()
        info = env.info
        if driver == "GreedyHAP":
            ctrl = GreedyHAP(env)
        elif driver == "MaxPressure":
            ctrl = MaxPressure(env)
        else:
            ctrl = FixedTime(env, cfg, fleet, net_dir=net_dir)
        ctrl.reset()
        traci = env._traci
        mv_rows, index = [], {}
        for i in env.intersections:
            for mv in env.movements[i]:
                lanes = env._lane_sets[i][mv]
                length = float(traci.lane.getLength(lanes[0]))
                index[(i, mv)] = len(mv_rows)
                mv_rows.append({"intersection": i, "movement": mv, "storage": float(env.storage[i][mv]),
                                "edge_length_m": length, "n_lanes": len(lanes),
                                "visible_frac": min(1.0, catch / length) if length > 0 else 1.0})
        down = []
        for i in env.intersections:
            for mv in env.movements[i]:
                out_edge = mv.split("->")[1]
                down.append([index[(j, mv2)] for j, mv2 in env.downstream_by_edge.get(out_edge, [])
                             if (j, mv2) in index])
        n_mv = len(mv_rows)
        storage = np.array([r["storage"] for r in mv_rows])
        steps, x_hat, true_q = [], [], []
        step = 0
        truncated = False
        while not truncated:
            xh = np.empty(n_mv)
            tq = np.empty(n_mv)
            for (i, mv), k in index.items():
                xh[k] = info["x_hat"][i][mv]
                tq[k] = info["true_queues"][i][mv]
            x_hat.append(xh)
            true_q.append(tq)
            steps.append(step)
            actions = ctrl.act(obs, info)
            obs, _, truncated, info = env.step(actions)
            step += 1
        m = metrics.compute(env.completed_trips(), env.true_queue_history(), fleet, cfg,
                            env.gmax_activation_rate())
        gridlock = 1.0 if env.pending_count() > 0 else 0.0
    finally:
        env.close()
    xh = np.vstack(x_hat)
    tq = np.vstack(true_q)
    vis = np.array([r["visible_frac"] for r in mv_rows])
    # Worst downstream SENSED occupancy, exactly as src.controllers.hap_pressure_inputs,
    # on the current scale (edge storage) and on the catchment-visible scale.
    occ_edge = np.divide(xh, storage, out=np.zeros_like(xh), where=storage > 0)
    occ_vis = np.divide(xh, storage * vis, out=np.zeros_like(xh), where=storage > 0)
    worst_edge = np.zeros_like(xh)
    worst_vis = np.zeros_like(xh)
    for k, ds in enumerate(down):
        if ds:
            worst_edge[:, k] = occ_edge[:, ds].max(axis=1)
            worst_vis[:, k] = occ_vis[:, ds].max(axis=1)
    n_t = xh.shape[0]
    samples = pd.DataFrame({
        "step": np.repeat(np.array(steps, dtype=np.int16), n_mv),
        "mv_idx": np.tile(np.arange(n_mv, dtype=np.int16), n_t),
        "x_hat": xh.ravel().astype(np.float32), "true_q": tq.ravel().astype(np.float32),
        "worst_down_edge": worst_edge.ravel().astype(np.float32),
        "worst_down_vis": worst_vis.ravel().astype(np.float32),
        "has_down": np.tile(np.array([bool(d) for d in down]), n_t),
    })
    for col, val in (("scenario", scenario), ("vc", vc), ("seed", seed), ("driver", driver)):
        samples[col] = val
    episode = {"scenario": scenario, "vc": vc, "seed": seed, "driver": driver, "gridlock": gridlock,
               "att": m["att"], "aql": m["aql"], "tp": m["tp"], "n_steps": n_t}
    movements = pd.DataFrame(mv_rows).assign(scenario=scenario, vc=vc, seed=seed, driver=driver,
                                             mv_idx=range(n_mv))
    return {"samples": samples, "episode": episode, "movements": movements}


def _revision() -> str:
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                         check=False).stdout.strip()
    if sha:
        return sha
    rev = ROOT / "REVISION"
    return rev.read_text().strip() if rev.exists() else "unknown"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--scenarios", nargs="+", choices=sorted(SCENARIO), default=["s1", "s2"])
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(6000, 6005)))
    ap.add_argument("--vcs", type=float, nargs="+", default=[0.85, 0.95, 1.05])
    ap.add_argument("--drivers", nargs="+", choices=DRIVERS, default=DRIVERS)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", default=None)
    ap.add_argument("--override", action="append", default=[], metavar="YAML",
                    help="experiment overlay deep-merged over --config (src.config)")
    args = ap.parse_args()

    cfg_path = ROOT / args.config
    cfg = load_config(cfg_path, args.override)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    out = Path(args.out) if args.out else ROOT / "results" / "diagnostics" / f"storage_occupancy_{stamp}"
    out.mkdir(parents=True, exist_ok=True)

    levels, route_check = {}, {}
    for sc in args.scenarios:
        _, name = SCENARIO[sc]
        for vc in args.vcs:
            net_dir, scale = build_level(sc, vc, cfg, out / "nets")
            levels[(sc, vc)] = (str(net_dir), scale)
            if abs(vc - 0.85) < 1e-9:
                prod = (ROOT / "nets" / name / f"{name}.rou.xml").read_bytes()
                route_check[sc] = prod == (net_dir / f"{name}.rou.xml").read_bytes()
    vm = psutil.virtual_memory()
    manifest = {
        "script": "scripts/storage_occupancy.py",
        "started_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "revision": _revision(), "config_sha256": hashlib.sha256(cfg_path.read_bytes()).hexdigest(),
        "args": vars(args), "provenance": provenance(cfg_path, args.override), "levels": {f"{k[0]}_vc{k[1]:.2f}": {"net_dir": v[0], "scale": v[1]}
                                       for k, v in levels.items()},
        "vc085_routes_identical_to_production": route_check,
        "catchment_length_m": cfg["hap"]["catchment_length_m"],
        "storage_aware_theta": cfg["hap"]["storage_aware_theta"],
        "packages": {p: metadata.version(p) for p in PACKAGES}, "host": platform.node(),
        "cpu_logical": psutil.cpu_count(), "ram_total_gb": round(vm.total / 2**30, 2),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(f"route check at v/c 0.85 vs production: {route_check}", flush=True)

    jobs = [(sc, vc, levels[(sc, vc)][0], seed, d, cfg) for sc in args.scenarios for vc in args.vcs
            for seed in args.seeds for d in args.drivers]
    print(f"{len(jobs)} episodes, {args.workers} workers -> {out}", flush=True)
    t0 = time.time()
    ctx = mp.get_context("spawn")
    n_workers = min(args.workers, len(jobs))
    with ctx.Pool(processes=n_workers, maxtasksperchild=1) as pool:
        results = pool.starmap(run_episode, jobs, chunksize=1)
    pd.concat([r["samples"] for r in results], ignore_index=True).to_parquet(out / "samples.parquet", index=False)
    pd.concat([r["movements"] for r in results], ignore_index=True).to_parquet(out / "movements.parquet",
                                                                               index=False)
    episodes = pd.DataFrame([r["episode"] for r in results])
    episodes.to_csv(out / "episodes.csv", index=False)
    manifest["total_wall_s"] = round(time.time() - t0, 1)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print(episodes.groupby(["scenario", "vc", "driver"])[["att", "aql", "gridlock"]].mean().round(2).to_string())
    print(f"total wall {manifest['total_wall_s']:.0f} s; outputs in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
