"""
Per-movement estimator calibration (Phase 1c Part A, PAPER_CHANGELOG P1c-1).

P1b-7 found Greedy HAP collapses under estimator="area" once composition
varies by movement: a SINGLE GLOBAL a_bar divided into queues whose
composition differs by movement produces a fixed, per-movement,
non-cancelling bias (a 75%-2W side street looks ~21% smaller than it is; a
bus/truck-heavy arterial looks ~12% larger) -- Remark 3's uniform-error-is-
free argument does not apply because the error is NOT uniform across
movements. The fix Remark 3 itself prescribes: calibrate a_bar PER MOVEMENT
instead of once globally.

This script:
  1. Calibrates a_bar_m per movement from one classified-count episode
     (estimator="count", the clean channel) -- the simulated stand-in for a
     one-hour count at camera commissioning. `Fleet.a_bar_for(composition)`
     does the math (src/hap.py); this script does the counting and I/O.
  2. Re-runs the P1b-7 comparison with per-movement calibration on: a
     three-way table (global a_bar / per-movement a_bar / count estimator)
     at composition_dispersion in {0, 0.5, 1.0} on S1 at nominal demand.
  3. Reports a staleness row: a_bar_m calibrated at d=0.5 but evaluated at
     d=1.0, bounding how stale a commissioning calibration can get as
     composition drifts before it needs recommissioning.
  4. Writes the PRODUCTION a_bar_per_movement.json into nets/<scenario>/ for
     BOTH S1 and S2 (at each scenario's own scale_nominal, the config's
     default composition_dispersion) -- this is what makes src/env.py's
     file-presence-based auto-load actually take effect for every
     subsequent default estimator="area" run.

Usage
-----
    python -m scripts.calibrate_estimator --out results/e0/abar   # read-only (default)
    python -m scripts.calibrate_estimator --quick                  # fast smoke test
    python -m scripts.calibrate_estimator --seeds 0 1 2 3 4 --out results/e0/abar
    python -m scripts.calibrate_estimator --install                # v2: write nets/<scenario>/

Every SUMO episode runs in its own freshly spawned process
(Pool(maxtasksperchild=1), tests/test_episode_isolation.py). READ-ONLY by
default: the per-movement calibration is written under --out; nets/ is
written only with --install, which v3 does not use (decision 0004: values
change through decision records).
"""
from __future__ import annotations

import argparse
import copy
import json
import multiprocessing as mp
import sys
import tempfile
from pathlib import Path
from typing import Dict, Tuple

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.calibrate_demand import (  # noqa: E402
    SCENARIOS,
    _od_setup,
    _prepare_net,
    _write_run,
)
from src import metrics  # noqa: E402
from src.controllers import GreedyHAP  # noqa: E402
from src.env import HAPLightEnv  # noqa: E402
from src.hap import Fleet  # noqa: E402

# S3 (decision 0010) is not a grid: its committed nets/omr4 already holds the
# nominal-scale routes, so its calibration episodes run on that directory.
NET_NAME = {**SCENARIOS, "s3_omr": "omr4"}

THREE_WAY_DISPERSIONS = (0.0, 0.5, 1.0)
STALE_CALIBRATED_AT = 0.5
STALE_EVALUATED_AT = 1.0


# --------------------------------------------------------------------------
# Calibration: one count-estimator episode -> per-movement a_bar_m
# --------------------------------------------------------------------------


def run_count_episode_and_calibrate(
    rundir: Path, cfg: dict, fleet: Fleet, seed: int = 0,
) -> Tuple[dict, Dict[str, float]]:
    """Drives ONE GreedyHAP episode with estimator="count" (the clean,
    non-circular channel -- mirrors a classified count at commissioning),
    both computing ATT/AQL/TP/PWD for that episode AND accumulating each
    movement's true_counts to fit a_bar_m = fleet.a_bar_for(shares).
    Movements never observed during the episode are simply absent from the
    returned dict; src/env.py falls back to the global fleet.a_bar for
    those. Returns (metrics_dict, a_bar_per_movement)."""
    env = HAPLightEnv(str(rundir), cfg, fleet, seed=seed, eta=0.0, estimator="count")
    try:
        obs = env.reset()
        ctrl = GreedyHAP(env)
        ctrl.reset()
        info = env.info
        totals: Dict[str, Dict[str, float]] = {}
        truncated = False
        while not truncated:
            actions = ctrl.act(obs, info)
            obs, reward, truncated, info = env.step(actions)
            for i in env.intersections:
                for mv, counts in info["true_counts"][i].items():
                    bucket = totals.setdefault(mv, {})
                    for cls, n in counts.items():
                        bucket[cls] = bucket.get(cls, 0.0) + n

        trips = env.completed_trips()
        m = metrics.compute(trips, env.true_queue_history(), fleet, cfg, env.gmax_activation_rate())
        metrics_out = {"trips": len(trips), "att": m["att"], "aql": m["aql"], "tp": m["tp"], "pwd": m["pwd"]}

        a_bar_m: Dict[str, float] = {}
        for mv, counts in totals.items():
            mass = sum(counts.values())
            if mass > 0:
                a_bar_m[mv] = fleet.a_bar_for(counts)
        return metrics_out, a_bar_m
    finally:
        env.close()


def run_area_episode(rundir: Path, cfg: dict, fleet: Fleet, seed: int = 0) -> dict:
    """Same as above but estimator="area" and no calibration bookkeeping --
    used for the "global" row (no a_bar_per_movement.json present in
    rundir) and the "per-movement" / "stale" rows (json written first)."""
    env = HAPLightEnv(str(rundir), cfg, fleet, seed=seed, eta=0.0, estimator="area")
    try:
        obs = env.reset()
        ctrl = GreedyHAP(env)
        ctrl.reset()
        info = env.info
        truncated = False
        while not truncated:
            actions = ctrl.act(obs, info)
            obs, reward, truncated, info = env.step(actions)
        trips = env.completed_trips()
        m = metrics.compute(trips, env.true_queue_history(), fleet, cfg, env.gmax_activation_rate())
        return {"trips": len(trips), "att": m["att"], "aql": m["aql"], "tp": m["tp"], "pwd": m["pwd"]}
    finally:
        env.close()


def estimator_job(job: tuple):
    """One episode in the current (fresh) process: ("count", rundir, cfg,
    fleet, seed) -> (metrics, a_bar_m); ("area", ...) -> metrics."""
    kind, rundir, cfg, fleet, seed = job
    if kind == "count":
        return run_count_episode_and_calibrate(rundir, cfg, fleet, seed=seed)
    if kind == "area":
        return run_area_episode(rundir, cfg, fleet, seed=seed)
    raise ValueError(f"unknown job kind {kind!r}")


def run_isolated(jobs: list[tuple], workers: int) -> list:
    """Fresh process per episode (CLAUDE.md; PAPER_CHANGELOG P4c-14)."""
    n_workers = max(1, min(workers, len(jobs)))
    ctx = mp.get_context("spawn")
    with ctx.Pool(processes=n_workers, maxtasksperchild=1) as pool:
        return pool.map(estimator_job, jobs, chunksize=1)


# --------------------------------------------------------------------------
# Part A deliverable: three-way table + staleness row
# --------------------------------------------------------------------------


def three_way_sweep(
    cfg: dict, fleet: Fleet, nets_dir: Path, workdir: Path,
    dispersions=THREE_WAY_DISPERSIONS, episode_s: float = 1800.0, seed: int = 0, workers: int = 6,
) -> dict:
    """Global a_bar vs per-movement a_bar vs count estimator on S1, each
    episode in its own process. Pass 1 runs the global-a_bar and count
    episodes (the count episode fits a_bar_m); pass 2 runs the per-movement
    and staleness episodes, which need pass 1's fits. Global and
    per-movement episodes use separate run directories, because
    HAPLightEnv auto-loads a_bar_per_movement.json from its net_dir."""
    scenario_key = "s1_arterial"
    name = SCENARIOS[scenario_key]
    nodes, edges, entry_edges, exit_edges, net_path = _prepare_net(scenario_key, cfg, nets_dir, workdir)

    nominal = (cfg.get("demand", {}) or {}).get("scale_nominal") or {}
    scale = nominal.get(scenario_key)
    if scale is None:
        print("  (no calibrated demand.scale_nominal.s1_arterial -- using 1.0; "
              "run scripts/calibrate_demand.py first for a meaningful result)")
        scale = 1.0

    cfg_run = copy.deepcopy(cfg)
    cfg_run["demand"]["episode_length_s"] = episode_s

    print(f"\nPer-movement estimator calibration -- three-way sweep on S1 "
          f"(scale={scale:.3f}, episode={episode_s:.0f}s, seed={seed})")

    def write(d: float, tag: str) -> Path:
        od_pairs, _, _, _, od_shares = _od_setup(cfg, fleet, nodes, edges, entry_edges, exit_edges, d)
        return _write_run(name, net_path, fleet, cfg_run, od_pairs, od_shares, scale, workdir / f"d{d}_{tag}")

    pass1 = []
    for d in dispersions:
        pass1.append(("area", write(d, "global"), cfg_run, fleet, seed))
        pass1.append(("count", write(d, "count"), cfg_run, fleet, seed))
    out1 = run_isolated(pass1, workers)
    global_m = {d: out1[2 * k] for k, d in enumerate(dispersions)}
    count_m = {d: out1[2 * k + 1][0] for k, d in enumerate(dispersions)}
    calibrations: dict[float, dict[str, float]] = {d: out1[2 * k + 1][1] for k, d in enumerate(dispersions)}

    pass2, keys = [], []
    for d in dispersions:
        rundir = write(d, "permv")
        (rundir / "a_bar_per_movement.json").write_text(json.dumps(calibrations[d], indent=2))
        pass2.append(("area", rundir, cfg_run, fleet, seed))
        keys.append(d)
    stale_cal = calibrations.get(STALE_CALIBRATED_AT)
    if stale_cal is not None and STALE_EVALUATED_AT in dispersions:
        rundir = write(STALE_EVALUATED_AT, f"stale_cal{STALE_CALIBRATED_AT}")
        (rundir / "a_bar_per_movement.json").write_text(json.dumps(stale_cal, indent=2))
        pass2.append(("area", rundir, cfg_run, fleet, seed))
        keys.append("stale")
    out2 = dict(zip(keys, run_isolated(pass2, workers)))

    print(f"  {'d':>5s} {'estimator':>13s} {'ATT':>8s} {'AQL':>8s} {'TP':>8s} {'PWD':>8s}")
    rows = []
    for d in dispersions:
        for label, m in (("global", global_m[d]), ("count", count_m[d]), ("per-movement", out2[d])):
            print(f"  {d:5.2f} {label:>13s} {m['att']:8.1f} {m['aql']:8.2f} {m['tp']:8.1f} {m['pwd']:8.2f}")
        c = count_m[d]
        gap = abs(out2[d]["tp"] - c["tp"]) / c["tp"] if c["tp"] else float("nan")
        rows.append({"dispersion": d, "global": global_m[d], "count": c, "per_movement": out2[d],
                     "n_calibrated_movements": len(calibrations[d]),
                     "per_movement_tp_gap_vs_count": gap})
    stale_row = out2.get("stale")
    if stale_row is not None:
        print(f"\nStaleness: a_bar_m calibrated at d={STALE_CALIBRATED_AT}, evaluated at "
              f"d={STALE_EVALUATED_AT}: ATT={stale_row['att']:.1f} AQL={stale_row['aql']:.2f} "
              f"TP={stale_row['tp']:.1f} PWD={stale_row['pwd']:.2f}")
    return {"rows": rows, "stale_row": stale_row, "calibrations": calibrations, "seed": seed}


# --------------------------------------------------------------------------
# Production install: write a_bar_per_movement.json into nets/<scenario>/
# --------------------------------------------------------------------------


def calibrate_movements(
    scenario_key: str, cfg: dict, fleet: Fleet, nets_dir: Path, seeds, workers: int = 6,
) -> dict:
    """The "deployed" calibration: one full-length (cfg's episode_length_s,
    mirroring a one-hour classified count) estimator="count" GreedyHAP
    episode per seed, at the scenario's scale_nominal and the config's
    composition_dispersion, each in its own process. Returns the per-seed
    fits and their per-movement mean. Writes nothing."""
    name = NET_NAME[scenario_key]
    nominal = (cfg.get("demand", {}) or {}).get("scale_nominal") or {}
    scale = nominal.get(scenario_key, 1.0)
    dispersion = cfg["demand"].get("composition_dispersion", 0.5)
    if scenario_key == "s3_omr":
        jobs = [("count", nets_dir / name, cfg, fleet, sd) for sd in seeds]
        out = run_isolated(jobs, workers)
    else:
        out = _grid_jobs(scenario_key, name, cfg, fleet, nets_dir, seeds, scale, dispersion, workers)
    per_seed = {sd: a for sd, (_, a) in zip(seeds, out)}
    movements = sorted(set().union(*[set(a) for a in per_seed.values()]))
    mean = {mv: sum(a[mv] for a in per_seed.values() if mv in a) / sum(mv in a for a in per_seed.values())
            for mv in movements}
    return {"scenario": scenario_key, "scale": scale, "dispersion": dispersion, "seeds": list(seeds),
            "per_seed": per_seed, "mean": mean,
            "metrics_per_seed": {sd: m for sd, (m, _) in zip(seeds, out)}}


def _grid_jobs(scenario_key, name, cfg, fleet, nets_dir, seeds, scale, dispersion, workers):
    with tempfile.TemporaryDirectory(prefix=f"haplight_abar_{name}_") as td:
        workdir = Path(td)
        nodes, edges, entry_edges, exit_edges, net_path = _prepare_net(scenario_key, cfg, nets_dir, workdir)
        od_pairs, _, _, _, od_shares = _od_setup(cfg, fleet, nodes, edges, entry_edges, exit_edges, dispersion)
        jobs = [("count", _write_run(name, net_path, fleet, cfg, od_pairs, od_shares, scale, workdir / f"seed{sd}"),
                 cfg, fleet, sd) for sd in seeds]
        return run_isolated(jobs, workers)


def install(scenario_key: str, a_bar_m: dict[str, float], nets_dir: Path) -> Path:
    """v2 behaviour: write the calibration where src/env.py auto-loads it.
    v3 changes this file only through a decision record."""
    out_path = nets_dir / NET_NAME[scenario_key] / "a_bar_per_movement.json"
    out_path.write_text(json.dumps(a_bar_m, indent=2))
    print(f"Installed {out_path} -- {len(a_bar_m)} movements")
    return out_path


# --------------------------------------------------------------------------


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--nets", default="nets")
    ap.add_argument("--episode-s", type=float, default=1800.0, help="diagnostic three-way sweep episode length")
    ap.add_argument("--seed", type=int, default=0, help="seed of the three-way sweep")
    ap.add_argument("--seeds", type=int, nargs="+", default=[0], help="seeds of the per-movement calibration")
    ap.add_argument("--workers", type=int, default=6, help="parallel SUMO processes (laptop: at most 6)")
    ap.add_argument("--quick", action="store_true", help="short episode -- smoke test only")
    ap.add_argument("--skip-sweep", action="store_true", help="skip the three-way diagnostic sweep")
    ap.add_argument("--out", default=None, help="directory for the JSON outputs")
    ap.add_argument("--scenarios", nargs="+", choices=sorted(NET_NAME), default=["s1_arterial", "s2_grid"],
                    help="per-movement calibration scenarios (s3_omr: decision 0010)")
    ap.add_argument("--install", action="store_true",
                    help="v2 behaviour: write the seed-mean calibration into nets/<scenario>/ (v3: do not)")
    ap.add_argument("--no-install", action="store_true", help="accepted for old commands; read-only is now the default")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text())
    nets_dir = Path(args.nets)
    fleet = Fleet.from_config(cfg)
    episode_s = 300.0 if args.quick else args.episode_s
    outdir = Path(args.out) if args.out else None
    if outdir:
        outdir.mkdir(parents=True, exist_ok=True)

    if not args.skip_sweep:
        with tempfile.TemporaryDirectory(prefix="haplight_estcal_") as td:
            sweep = three_way_sweep(cfg, fleet, nets_dir, Path(td), episode_s=episode_s, seed=args.seed,
                                    workers=args.workers)
        if outdir:
            (outdir / "three_way_sweep.json").write_text(json.dumps(sweep, indent=2))

    print()
    for sk in args.scenarios:
        res = calibrate_movements(sk, cfg, fleet, nets_dir, args.seeds, workers=args.workers)
        installed = nets_dir / NET_NAME[sk] / "a_bar_per_movement.json"
        if installed.exists():
            current = json.loads(installed.read_text())
            res["installed"] = current
            common = sorted(set(current) & set(res["mean"]))
            rel = [abs(res["mean"][mv] - current[mv]) / current[mv] for mv in common if current[mv]]
            print(f"{sk}: {len(res['mean'])} movements calibrated over seeds {args.seeds}; "
                  f"vs installed ({len(current)} movements): max relative change "
                  f"{max(rel) if rel else float('nan'):.3%}, median {sorted(rel)[len(rel) // 2] if rel else float('nan'):.3%}")
        if outdir:
            (outdir / f"a_bar_{sk}.json").write_text(json.dumps(res, indent=2))
        if args.install:
            install(sk, res["mean"], nets_dir)
    if not args.install:
        print("Read-only: nets/*/a_bar_per_movement.json not changed (use a decision record).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
