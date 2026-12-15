"""
Diagnostic D01: how large is the Certified Action Set in practice?

The S1 smoke test (2026-12-15) found CAS(0.2, 0) holding 1.1 phases on average
and a single phase about 90 % of the time, i.e. the policy would almost always
be forced to the greedy action. This records, for full episodes, every
decision's pressures over the allowed phases, so the set size for ANY
(gamma, C) can be computed afterwards without re-simulating. It informs the E5
(gamma, C) grid; it tests no hypothesis. Seeds come from a diagnostic range
(default 5000+), disjoint from the evaluation seeds in configs/default.yaml.

Drivers (who chooses the executed action; recording is identical):
  greedy   GreedyHAP with the CAS's storage-awareness (states near greedy control)
  random   uniform over the g_min mask (worst-case states, as in P5-2)

Usage
-----
  uv run python -m scripts.cas_set_size --workers 6
  uv run python -m scripts.cas_set_size --scenarios s1 s2 --seeds 5000 5001 --etas 0 0.6 \\
      --drivers greedy random --workers 48 --out results/diagnostics/cas_set_size_server

Output: <out>/decisions.parquet (one row per decision and intersection, with the
allowed-phase pressures sorted in descending order), <out>/summary.csv (set size
over the (gamma, C) grid) and <out>/manifest.json.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import json
import multiprocessing as mp
import platform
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

from src.cas import CertifiedActionSet, certified_set_size
from src.controllers import GreedyHAP
from src.env import HAPLightEnv
from src.hap import Fleet

SCENARIO_NET = {"s1": "arterial5", "s2": "grid4x4"}
GAMMAS = [0.0, 0.1, 0.2, 0.3, 0.5, 0.7, 0.9]
# C is reported as a multiple of the median positive P* of the same scenario, so
# the grid is unit-free; the absolute value is written next to it.
C_REL = [0.0, 0.05, 0.1, 0.25, 0.5, 1.0]
PACKAGES = ["eclipse-sumo", "libsumo", "numpy", "torch", "pandas", "pyarrow"]


def run_episode(scenario: str, seed: int, eta: float, driver: str, cfg: dict) -> list[dict]:
    fleet = Fleet.from_config(cfg)
    env = HAPLightEnv(str(ROOT / "nets" / SCENARIO_NET[scenario]), cfg, fleet, seed=seed,
                      eta=eta, estimator="area")
    rng = np.random.default_rng(seed)
    rows: list[dict] = []
    try:
        obs = env.reset()
        info = env.info
        cas = CertifiedActionSet.from_config(env, cfg)
        greedy = GreedyHAP(env, storage_aware=cas.storage_aware, theta=cas.theta)
        step = 0
        truncated = False
        while not truncated:
            p = cas.pressures(info)
            for i in env.intersections:
                allowed = info["action_masks"][i]
                rows.append({
                    "scenario": scenario, "seed": seed, "eta": eta, "driver": driver,
                    "step": step, "intersection": i, "n_phases": len(allowed),
                    "pressures_desc": sorted(p[i][allowed].tolist(), reverse=True),
                })
            if driver == "greedy":
                actions = greedy.act(obs, info)
            else:
                actions = {i: int(rng.choice(np.flatnonzero(info["action_masks"][i])))
                           for i in env.intersections}
            obs, _, truncated, info = env.step(actions)
            step += 1
    finally:
        env.close()
    return rows


def summarise(df: pd.DataFrame) -> pd.DataFrame:
    out = []
    for (scenario, driver, eta), g in df.groupby(["scenario", "driver", "eta"]):
        pressures = [np.asarray(x) for x in g["pressures_desc"]]
        p_star = np.array([x[0] for x in pressures])
        scale = float(np.median(p_star[p_star > 0])) if (p_star > 0).any() else 1.0
        for gamma in GAMMAS:
            for c_rel in C_REL:
                C = c_rel * scale
                sizes = np.array([certified_set_size(x, gamma, C) for x in pressures])
                n_allowed = np.array([len(x) for x in pressures])
                free = n_allowed > 1  # decisions where g_min leaves a choice at all
                out.append({
                    "scenario": scenario, "driver": driver, "eta": eta,
                    "gamma": gamma, "C_rel": c_rel, "C_abs": C, "p_star_median_pos": scale,
                    "n_decisions": len(sizes), "n_free": int(free.sum()),
                    "mean_size_free": float(sizes[free].mean()) if free.any() else float("nan"),
                    "singleton_rate_free": float((sizes[free] == 1).mean()) if free.any() else float("nan"),
                    "mean_fraction_of_allowed_free": float((sizes[free] / n_allowed[free]).mean())
                    if free.any() else float("nan"),
                })
    return pd.DataFrame(out)


def _revision() -> str:
    sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True,
                         check=False).stdout.strip()
    if sha:
        return sha
    rev = ROOT / "REVISION"  # written by scripts/server/push_code.sh (no .git on the server)
    return rev.read_text().strip() if rev.exists() else "unknown"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--scenarios", nargs="+", choices=sorted(SCENARIO_NET), default=["s1", "s2"])
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(5000, 5005)))
    ap.add_argument("--etas", type=float, nargs="+", default=[0.0, 0.6])
    ap.add_argument("--drivers", nargs="+", choices=["greedy", "random"], default=["greedy", "random"])
    ap.add_argument("--episode-length-s", type=float, default=None)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    cfg_path = ROOT / args.config
    cfg = yaml.safe_load(cfg_path.read_text())
    if args.episode_length_s is not None:
        cfg = copy.deepcopy(cfg)
        cfg["demand"]["episode_length_s"] = args.episode_length_s
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    out = Path(args.out) if args.out else ROOT / "results" / "diagnostics" / f"cas_set_size_{stamp}"
    out.mkdir(parents=True, exist_ok=True)
    vm = psutil.virtual_memory()
    manifest = {
        "script": "scripts/cas_set_size.py", "started_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "revision": _revision(), "config_sha256": hashlib.sha256(cfg_path.read_bytes()).hexdigest(),
        "cas_config": cfg["rl"]["cas"], "args": vars(args), "gammas": GAMMAS, "c_rel": C_REL,
        "packages": {p: metadata.version(p) for p in PACKAGES}, "host": platform.node(),
        "cpu_logical": psutil.cpu_count(), "ram_total_gb": round(vm.total / 2**30, 2),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))

    jobs = [(sc, seed, eta, d, cfg) for sc in args.scenarios for seed in args.seeds
            for eta in args.etas for d in args.drivers]
    print(f"{len(jobs)} episodes, {args.workers} workers -> {out}", flush=True)
    t0 = time.time()
    ctx = mp.get_context("spawn")
    n_workers = min(args.workers, len(jobs))
    with ctx.Pool(processes=n_workers, maxtasksperchild=1) as pool:
        results = pool.starmap(run_episode, jobs, chunksize=1)
    df = pd.DataFrame([r for rows in results for r in rows])
    df.to_parquet(out / "decisions.parquet", index=False)
    summary = summarise(df)
    summary.to_csv(out / "summary.csv", index=False)
    manifest["total_wall_s"] = round(time.time() - t0, 1)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))

    view = summary[summary.C_rel.isin([0.0, 0.1, 0.5])]
    print(view.pivot_table(index=["scenario", "driver", "eta", "C_rel"], columns="gamma",
                           values="mean_size_free").round(2).to_string())
    print(f"total wall {manifest['total_wall_s']:.0f} s; outputs in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
