"""
Experiment T (plan): numerical check of the CAS stability statement on the
store-and-forward simulator (src/sfsim.py). For an isolated two-phase
intersection and an S1-like corridor with routing, runs greedy and
CAS-constrained policies (adversarial and random inside the CAS) over a grid
of loads, C and gamma, several seeds, long horizons. Writes one row per run
(grid.csv), a manifest, and two figures: measured time-average queue against
the predicted bound (B0 + N C)/eps, and growth slope against load.

Usage
-----
  uv run python -m scripts.theorem_check --workers 6
  uv run python -m scripts.theorem_check --workers 48 --T 100000 --out results/theory/T_server
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import multiprocessing as mp
import sys
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.sfsim import isolated_intersection, predicted_bound, simulate, tandem

LOADS = [0.5, 0.7, 0.8, 0.9, 0.95, 1.02, 1.1]
CS = [0.0, 100.0, 200.0, 400.0, 800.0]
GAMMAS = [0.0, 0.3]
POLICIES = ["greedy", "cas_worst", "cas_random"]


def run_one(topology: str, load: float, gamma: float, C: float, policy: str, seed: int, T: int) -> dict:
    base = isolated_intersection() if topology == "isolated" else tandem()
    net = base.scaled(load / base.loads().max())
    r = simulate(net, policy, gamma, C, T=T, seed=seed)
    bound = predicted_bound(net, gamma, C) if topology == "isolated" else float("nan")
    return {"topology": topology, "load": load, "gamma": gamma, "C": C, "policy": policy, "seed": seed,
            "T": T, "time_avg": r["time_avg_second_half"], "slope": r["slope"],
            "final_total": r["final_total"], "predicted_bound": bound,
            "inside_shrunk_region": load < 1 - gamma}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--T", type=int, default=50000)
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2, 3, 4])
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    out = Path(args.out) if args.out else ROOT / "results" / "theory" / f"T_{dt.datetime.now():%Y%m%d_%H%M%S}"
    out.mkdir(parents=True, exist_ok=True)

    jobs = []
    for topology in ("isolated", "tandem"):
        for load in LOADS:
            for gamma in GAMMAS:
                for C in CS:
                    for policy in POLICIES:
                        if policy == "greedy" and (C > 0 or gamma > 0):
                            continue  # greedy ignores the slack
                        for seed in args.seeds:
                            jobs.append((topology, load, gamma, C, policy, seed, args.T))
    print(f"{len(jobs)} runs, {args.workers} workers -> {out}", flush=True)
    t0 = time.time()
    with mp.get_context("spawn").Pool(processes=args.workers) as pool:  # no SUMO: no per-episode process needed
        rows = pool.starmap(run_one, jobs, chunksize=1)
    df = pd.DataFrame(rows)
    df.to_csv(out / "grid.csv", index=False)

    # Pass/fail summary of the statement being checked.
    iso = df[df.topology == "isolated"]
    inside = iso[iso.inside_shrunk_region & (iso.policy != "greedy")]
    summary = {
        "runs": len(df),
        "isolated_inside_max_ratio_to_bound": float((inside.time_avg / inside.predicted_bound).max()),
        "isolated_inside_all_below_bound": bool((inside.time_avg < inside.predicted_bound).all()),
        "max_slope_inside_capacity": float(df[df.load < 1].slope.abs().max()),
        "min_slope_outside_capacity": float(df[df.load > 1].slope.min()),
        "wall_s": round(time.time() - t0, 1),
    }
    (out / "manifest.json").write_text(json.dumps({"args": vars(args), "loads": LOADS, "Cs": CS,
                                                   "gammas": GAMMAS, "summary": summary}, indent=2))
    print(json.dumps(summary, indent=2))

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    ax = axes[0]
    sub = iso[(iso.policy == "cas_worst") & (iso.gamma == 0.0) & (iso.load < 1)]
    for load, g in sub.groupby("load"):
        m = g.groupby("C").agg(avg=("time_avg", "mean"), bound=("predicted_bound", "first"))
        ax.plot(m.index, m.avg, "o-", label=f"measured, load {load}")
        ax.plot(m.index, m.bound, "--", color=ax.lines[-1].get_color(), alpha=0.6)
    ax.set_yscale("log")
    ax.set_xlabel("C")
    ax.set_ylabel("time-average total queue (weight units)")
    ax.set_title("Adversarial CAS, isolated: measured (solid) vs bound (dashed)", fontsize=9)
    ax.legend(fontsize=7)
    ax = axes[1]
    for (topology, policy), g in df[(df.gamma == 0.0) & (df.C.isin([0.0, 800.0]))].groupby(["topology", "policy"]):
        m = g.groupby("load").slope.mean()
        ax.plot(m.index, m.values, "o-", label=f"{topology}, {policy}")
    ax.axvline(1.0, color="grey", lw=0.8)
    ax.set_xlabel("load (max over intersections)")
    ax.set_ylabel("growth slope of total queue (per slot)")
    ax.set_title("Stable below load 1, divergent above", fontsize=9)
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(out / "theorem_check.png", dpi=150)
    print(f"total wall {summary['wall_s']:.0f} s; outputs in {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
