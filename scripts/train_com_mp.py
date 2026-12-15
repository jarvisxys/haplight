"""
MAPPO training for the Com-MP baseline (src/com_mp.py, decision 0011).

Same budget, seeds, eta draw, worker isolation and watchdog as
scripts/train_baseline.py: cfg["rl"]["ppo"]["iterations"] iterations of
parallel_episodes episodes, eta ~ U(0, 0.6) per episode, one fresh process
per episode.

Usage
-----
    python -m scripts.train_com_mp --scenario s2
    python -m scripts.train_com_mp --scenario s2 --quick --iterations 2 --n-envs 1
"""
from __future__ import annotations

import argparse
import csv
import json
import multiprocessing as mp
import os
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pyarrow  # noqa: F401  (before libsumo, see CLAUDE.md)
import torch

from scripts.train import check_iteration_contention, run_workers_with_watchdog
from src.com_mp import (
    ComMPActorCritic,
    ComMPAgent,
    ComMPTrainer,
    Sample,
    ValueNormalizer,
    interval_reward,
)
from src.env import HAPLightEnv
from src.config import load_config
from src.hap import Fleet

SCENARIO_NET = {"s1": "arterial5", "s2": "grid4x4", "s3": "omr4"}


def run_com_mp_episode(state: dict, cfg: dict, net_dir: str, run_seed: int, iteration: int,
                       worker_id: int, eta: float) -> dict:
    """One training episode. Module-level so spawn can pickle it."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    seed = int(np.random.SeedSequence([run_seed, iteration, worker_id]).generate_state(1)[0] % (2**31 - 1))
    torch.manual_seed(seed)
    net = ComMPActorCritic(cfg)
    net.load_state_dict(state["net"])
    net.eval()
    norm = ValueNormalizer()
    norm.load_state_dict(state["normalizer"])

    env = HAPLightEnv(net_dir, cfg, Fleet.from_config(cfg), seed=seed, eta=eta, estimator="area")
    try:
        env.reset()
        info = env.info
        agent = ComMPAgent(env, cfg, net, norm)
        trajs = {i: [] for i in env.intersections}
        q_prev = dict(info["true_queue_total_veh"])
        truncated = False
        while not truncated:
            actions, meta = agent.act(info)
            _, _, truncated, info = env.step(actions)
            q_now = info["true_queue_total_veh"]
            for i in env.intersections:
                obs, ctx, pmap, a, lp, v, valid = meta[i]
                trajs[i].append(Sample(obs, ctx, pmap, a, lp, v,
                                       interval_reward(q_prev[i], q_now[i], cfg), valid))
            q_prev = dict(q_now)
        _, meta = agent.act(info)  # V(s_T): episodes end by truncation
        boot = {i: meta[i][5] for i in env.intersections}
        returns = [sum(s.reward for s in t) for t in trajs.values()]
        return {"episodes": [(trajs[i], boot[i]) for i in env.intersections],
                "episode_return": float(np.mean(returns))}
    finally:
        env.close()


def _state(net: ComMPActorCritic, norm: ValueNormalizer) -> dict:
    return {"net": {k: v.detach().cpu().clone() for k, v in net.state_dict().items()},
            "normalizer": norm.state_dict()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--scenario", choices=sorted(SCENARIO_NET), default="s2")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--net-dir", default=None,
                    help="net directory instead of the scenario's nets/<name> (benchmark nets, G02)")
    ap.add_argument("--override", action="append", default=[], metavar="YAML",
                    help="experiment overlay deep-merged over --config (repeatable, in order)")
    ap.add_argument("--iterations", type=int, default=None)
    ap.add_argument("--n-envs", type=int, default=None)
    ap.add_argument("--out", default="results_baselines")
    ap.add_argument("--resume", default=None)
    ap.add_argument("--quick", action="store_true", help="300 s episodes, smoke test only")
    ap.add_argument("--worker-timeout-s", type=float, default=900.0)
    ap.add_argument("--worker-max-retries", type=int, default=2)
    args = ap.parse_args()

    cfg = load_config(args.config, args.override)
    if args.quick:
        cfg["demand"]["episode_length_s"] = 300.0
    net_dir = Path(args.net_dir) if args.net_dir else Path("nets") / SCENARIO_NET[args.scenario]
    iterations = args.iterations or int(cfg["rl"]["ppo"]["iterations"])
    n_envs = args.n_envs or min(int(cfg["rl"]["ppo"]["parallel_episodes"]), max(1, (os.cpu_count() or 2) - 1))

    net = ComMPActorCritic(cfg)
    trainer = ComMPTrainer(net, cfg)
    start, out_dir = 0, None
    if args.resume:
        ck = torch.load(args.resume, map_location="cpu")
        net.load_state_dict(ck["net"])
        trainer.opt.load_state_dict(ck["optimizer"])
        trainer.normalizer.load_state_dict(ck["normalizer"])
        start, out_dir = ck["iteration"] + 1, Path(ck["out_dir"])
    if out_dir is None:
        out_dir = Path(args.out) / f"com_mp_{args.scenario}_seed{args.seed}_{int(time.time())}"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "metadata.json").write_text(json.dumps({
        "baseline": "com_mp", "scenario": args.scenario, "net_dir": str(net_dir), "seed": args.seed,
        "n_envs": n_envs, "iterations": iterations, "quick": args.quick,
        "params": sum(p.numel() for p in net.parameters()),
    }, indent=2))
    print(f"com_mp: {sum(p.numel() for p in net.parameters())} params, {n_envs} envs, "
          f"{iterations} iterations, out={out_dir}", flush=True)

    csv_path = out_dir / "train_log.csv"
    new = not csv_path.exists()
    fh = open(csv_path, "a", newline="")
    w = csv.writer(fh)
    if new:
        w.writerow(["iteration", "mean_return", "entropy", "value_loss", "policy_loss",
                    "approx_kl", "actor_fraction", "wall_clock_s"])

    ctx = mp.get_context("spawn")
    wall: list[float] = []
    for it in range(start, iterations):
        t0 = time.time()
        trainer.set_lr(it, iterations)
        state = _state(net, trainer.normalizer)
        etas = np.random.default_rng(np.random.SeedSequence([args.seed, it])).uniform(0.0, 0.6, size=n_envs)
        wargs = [(state, cfg, str(net_dir), args.seed, it, k, float(etas[k])) for k in range(n_envs)]
        # always a fresh process per episode (train.py's watchdog pool,
        # maxtasksperchild=1); no in-process --sequential mode on purpose
        results, _ = run_workers_with_watchdog(ctx, wargs, n_envs, args.worker_timeout_s,
                                               args.worker_max_retries, worker_fn=run_com_mp_episode)
        episodes = [e for r in results for e in r["episodes"]]
        stats = trainer.update(episodes)
        mean_ret = float(np.mean([r["episode_return"] for r in results]))
        dt = time.time() - t0
        w.writerow([it, mean_ret, stats.get("entropy"), stats.get("value_loss"), stats.get("policy_loss"),
                    stats.get("approx_kl"), stats.get("actor_fraction"), dt])
        fh.flush()
        print(f"[com_mp] iter {it}: return={mean_ret:.2f} entropy={stats.get('entropy', float('nan')):.3f} "
              f"actor_frac={stats.get('actor_fraction', float('nan')):.2f} wall={dt:.1f}s", flush=True)
        warn = check_iteration_contention(wall, dt)
        if warn:
            print(warn, flush=True)
        wall.append(dt)
        torch.save({"net": net.state_dict(), "optimizer": trainer.opt.state_dict(),
                    "normalizer": trainer.normalizer.state_dict(), "iteration": it,
                    "out_dir": str(out_dir)}, out_dir / "checkpoint.pt")
    fh.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
