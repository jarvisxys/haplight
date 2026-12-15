"""E10 deployability: parameter count, per-decision CPU latency measured in situ, sensing
bytes per decision, and recorded observations for the ONNX check (vision/onnx_check.py).

HAPLight-RL with the Certified Action Set runs a real episode per scenario; every decision
times (a) the CAS mask for all intersections and (b) each intersection's policy forward pass
(torch, CPU, one thread). Latency does not depend on the weights, but the final E10 numbers
use E1's checkpoint (`--checkpoint`); `--random-init` is for dry runs and is recorded.

    uv run python -m scripts.deployability --checkpoint <ckpt.pt> \
        --override experiments/E05_cas_grid/cas_c6.yaml --out D:/haplight-data/runs/E10

Run with nothing else on the machine: timings are wall-clock.
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import platform
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.evaluate_policy import SCENARIO_NET, HAPLightRLController  # noqa: E402
from src.config import load_config, provenance  # noqa: E402
from src.env import HAPLightEnv  # noqa: E402
from src.hap import Fleet  # noqa: E402
from src.policy import HAPLightPolicy  # noqa: E402

# Sensing payload per decision (fixed before measuring): each movement's three sensed
# weight estimates (queued x, approaching u, downstream) as float32, plus one float32
# aggregate pressure per neighbour message. Everything else in the observation (phase
# flags, mu, timers) is local state the controller already holds.
BYTES_PER_MOVEMENT = 3 * 4
BYTES_PER_NEIGHBOUR = 4
N_SAMPLES = 50  # decisions recorded for the ONNX check


def pct(a, q):
    return float(np.percentile(np.asarray(a) * 1e3, q))  # seconds -> ms


def run_scenario(job: dict) -> dict:
    torch.set_num_threads(1)
    cfg = job["cfg"]
    fleet = Fleet.from_config(cfg)
    env = HAPLightEnv(job["net_dir"], cfg, fleet, seed=job["seed"], eta=job["eta"], estimator="area")
    torch.manual_seed(0)  # only matters for --random-init dry runs
    policy = HAPLightPolicy(cfg)
    if job["state_dict"] is not None:
        policy.load_state_dict(job["state_dict"])
    policy.eval()
    ctl = HAPLightRLController(env, policy, B=None, use_filter=False, use_cas=True)
    obs = env.reset()
    ctl.reset()
    info = env.info

    t_cas, t_pol, samples = [], [], []
    for step in range(job["decisions"]):
        t0 = time.perf_counter()
        masks = ctl.cas.masks(info)
        t_cas.append(time.perf_counter() - t0)
        actions = {}
        for i in env.intersections:
            t1 = time.perf_counter()
            with torch.no_grad():
                logits, _ = policy.forward(obs[i], ctl.phase_idx[i], masks[i])
            a = int(torch.argmax(logits).item())
            t_pol.append(time.perf_counter() - t1)
            actions[i] = a
            if step < N_SAMPLES:
                samples.append({"obs": np.asarray(obs[i], np.float32), "phases": ctl.phase_idx[i],
                                "mask": np.asarray(masks[i], bool), "logits": logits.numpy().copy()})
        obs, _, truncated, info = env.step(actions)
        if truncated:
            break

    n_nb = int(cfg["rl"]["obs"]["n_neighbours"])
    shapes = sorted({(len(env.movements[i]), len(env.phases[i])) for i in env.intersections})
    bytes_per_int = {i: BYTES_PER_MOVEMENT * len(env.movements[i]) + BYTES_PER_NEIGHBOUR * n_nb
                     for i in env.intersections}
    return {
        "scenario": job["scenario"], "n_intersections": len(env.intersections),
        "decisions": len(t_cas), "shapes_movements_phases": shapes,
        "policy_ms_per_intersection": {"median": pct(t_pol, 50), "p90": pct(t_pol, 90), "p99": pct(t_pol, 99)},
        "cas_ms_per_decision_all_intersections": {"median": pct(t_cas, 50), "p99": pct(t_cas, 99)},
        "cas_ms_per_intersection_median": pct(t_cas, 50) / len(env.intersections),
        "sensing_bytes_per_intersection": {"min": min(bytes_per_int.values()),
                                           "max": max(bytes_per_int.values())},
        "decision_interval_s": float(cfg["signal"]["decision_interval_s"]),
        "samples": samples,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--checkpoint", type=Path)
    ap.add_argument("--random-init", action="store_true", help="dry run without a checkpoint")
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--override", action="append", default=[])
    ap.add_argument("--scenarios", nargs="+", default=["s1", "s2", "s3"])
    ap.add_argument("--decisions", type=int, default=300)
    ap.add_argument("--eta", type=float, default=0.6)
    ap.add_argument("--seed", type=int, default=2000)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if (args.checkpoint is None) == (not args.random_init):
        ap.error("give exactly one of --checkpoint or --random-init")

    cfg = load_config(args.config, args.override)
    state = None
    if args.checkpoint:
        state = torch.load(args.checkpoint, map_location="cpu", weights_only=False)["policy"]
    params = HAPLightPolicy(cfg).param_count()
    assert params == int(cfg["rl"]["net"]["expected_param_count"]), params

    args.out.mkdir(parents=True, exist_ok=False)
    jobs = [{"scenario": s, "net_dir": str(Path("nets") / SCENARIO_NET[s]), "cfg": cfg, "seed": args.seed,
             "eta": args.eta, "decisions": args.decisions, "state_dict": state} for s in args.scenarios]
    n_workers = 1  # sequential: timings must not compete with each other
    with mp.Pool(processes=n_workers, maxtasksperchild=1) as pool:
        results = list(pool.imap(run_scenario, jobs, chunksize=1))

    summary = {"param_count": params, "checkpoint": str(args.checkpoint) if args.checkpoint else None,
               "random_init": args.random_init, "eta": args.eta, "seed": args.seed,
               "torch": torch.__version__, "threads": 1, "cpu": platform.processor(),
               "machine": platform.machine(), "provenance": provenance(args.config, args.override),
               "scenarios": {}}
    for r in results:
        samples = r.pop("samples")
        (args.out / f"samples_{r['scenario']}.json").write_text(json.dumps([
            {"obs": x["obs"].tolist(), "phases": x["phases"], "mask": x["mask"].tolist(),
             "logits": x["logits"].tolist()} for x in samples]), encoding="utf-8")
        summary["scenarios"][r["scenario"]] = r
    (args.out / "latency.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "provenance"}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
