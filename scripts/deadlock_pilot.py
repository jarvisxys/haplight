"""
Diagnostic D05: deadlock base rates under stress on the protected nets, for
designing E4 (the deadlock power study, plan H6).

The plan powers E4 for "5 % vs 1 %" deadlock rates with 200 paired episodes per
cell. Decision 0013 found no gridlock for MaxPressure or GreedyHAP at a
stationary v/c 1.05 and a storage barrier that never engages, so before E4 is
pre-registered we need the rates where they actually occur. This pilot runs the
non-learned methods over stress conditions and records, per episode, the
decision-0014 end state (deadlock = vehicles inside and no trip completed in the
last evaluation.deadlock_window_s; unserved demand = vehicles still waiting to
enter), the arrival gaps, and a shadow measurement of the storage barrier for a
grid of theta values (whatever method drives).

Conditions are tokens "vc<level>", optionally followed by "+surge" (demand.surge,
a 15-min multiplier) and/or "+incident" (stress.incident: a broken-down car in the
kerb lane of the busiest signal-to-signal link, src/stress.py; diagnostic D06). Nets are built with scripts/build_nets.py at
scale = scale_nominal * level / 0.85 into <out>/nets/, with the production
a_bar_per_movement.json copied in. The v/c 0.85 build (no surge) is checked
byte-for-byte against the production route file.

Pilot seeds must be disjoint from E4's confirmatory seeds; pilot data is never
used in a confirmatory test (experiments/E04_deadlock_power/pilot.md).

E4 (decision 0021) runs the same episode code with --eta 0.6, the E1 CAS overlay
(--override) and two learned drivers: "HAPLight-RL" (the policy under the CAS) and
"HAPLight-RL-unconstrained" (g_min mask only). Each takes a list of checkpoints, one
per training seed; the k-th entry of --seeds uses checkpoint k mod len(list), so every
method is paired on the same demand seed. The pilot's defaults (eta 0, classical drivers,
no overlay) are unchanged.

Usage
-----
  uv run python -m scripts.deadlock_pilot --workers 6 --out results/diagnostics/d05_deadlock_pilot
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import metrics
from src.config import load_config, provenance
from src.controllers import CABP, FixedTime, GreedyHAP, MaxPressure, hap_pressure_inputs
from src.env import HAPLightEnv
from src.hap import Fleet, greedy_phase

SCENARIO = {"s1": ("s1_arterial", "arterial5"), "s2": ("s2_grid", "grid4x4"), "s3": ("s3_omr", "omr4")}
DRIVERS = ["FixedTime", "MaxPressure", "GreedyHAP", "GreedyHAP-SA", "CABP"]
LEARNED = ["HAPLight-RL", "HAPLight-RL-unconstrained"]  # E4 (decision 0021); need checkpoints
THETAS = [0.05, 0.10, 0.15, 0.20, 0.30]
PACKAGES = ["eclipse-sumo", "libsumo", "numpy", "pandas", "pyarrow"]


def parse_condition(token: str) -> tuple[float, bool, bool]:
    """"vc1.05" -> (1.05, False, False); "vc0.85+surge" -> (0.85, True, False);
    "vc1.05+incident" -> (1.05, False, True); "vc1.05+surge+incident" -> both."""
    base, *extras = token.split("+")
    if not base.startswith("vc") or any(e not in ("surge", "incident") for e in extras) \
            or len(set(extras)) != len(extras):
        raise ValueError(f"condition must be vc<level>[+surge][+incident], got {token!r}")
    return float(base[2:]), "surge" in extras, "incident" in extras


def demand_token(token: str) -> str:
    """The token without "+incident": the incident does not change the route file."""
    return "+".join(t for t in token.split("+") if t != "incident")


def build_level(scenario: str, token: str, cfg: dict, config_path: Path, out_nets: Path) -> tuple[Path, float]:
    key, name = SCENARIO[scenario]
    token = demand_token(token)
    vc, surge, _ = parse_condition(token)
    scale = float(cfg["demand"]["scale_nominal"][key]) * vc / 0.85
    dest = out_nets / f"{scenario}_{token.replace('+', '_')}"
    if not (dest / name / f"{name}.sumocfg").exists():
        cmd = [sys.executable, "-m", "scripts.build_nets", "--config", str(config_path), "--scenario", scenario,
               "--out", str(dest), "--demand-scale", f"{scale:.6f}"]
        if surge:
            cmd.append("--surge")
        subprocess.run(cmd, cwd=ROOT, check=True, capture_output=True, text=True)
        shutil.copy(ROOT / "nets" / name / "a_bar_per_movement.json", dest / name / "a_bar_per_movement.json")
    return dest / name, scale


def _make_controller(driver: str, env, cfg: dict, fleet: Fleet, net_dir: str, checkpoint: str | None = None):
    if driver in LEARNED:
        import torch

        from scripts.evaluate_policy import HAPLightRLController
        from src.policy import HAPLightPolicy

        policy = HAPLightPolicy(cfg)
        policy.load_state_dict(torch.load(checkpoint, map_location="cpu")["policy"])
        policy.eval()
        return HAPLightRLController(env, policy, float("nan"), use_filter=False,
                                    use_cas=(driver == "HAPLight-RL"))
    if driver == "FixedTime":
        return FixedTime(env, cfg, fleet, net_dir=net_dir)
    if driver == "MaxPressure":
        return MaxPressure(env)
    if driver == "GreedyHAP":
        return GreedyHAP(env)
    if driver == "GreedyHAP-SA":
        return GreedyHAP(env, storage_aware=True)
    if driver == "CABP":
        return CABP(env)
    raise ValueError(driver)


def run_episode(scenario: str, token: str, net_dir: str, seed: int, driver: str, cfg: dict,
                eta: float = 0.0, checkpoint: str | None = None, estimator: str = "area") -> dict:
    fleet = Fleet.from_config(cfg)
    _, _, with_incident = parse_condition(token)
    incident = dict(cfg["stress"]["incident"], edge="auto") if with_incident else None
    env = HAPLightEnv(net_dir, cfg, fleet, seed=seed, eta=eta, estimator=estimator,
                      in_edge_counts=(driver == "CABP"), incident=incident, measure_spillback=True)
    theta_cfg = float(cfg["hap"]["storage_aware_theta"])
    engaged = {t: 0 for t in THETAS}
    disagree = 0
    n_dec = 0
    try:
        obs = env.reset()
        info = env.info
        ctrl = _make_controller(driver, env, cfg, fleet, net_dir, checkpoint)
        ctrl.reset()
        truncated = False
        while not truncated:
            # Shadow storage barrier: does it engage at intersection i (any
            # movement's mu cut), and would storage-aware greedy pick a
            # different phase from plain greedy at the configured theta?
            for i in env.intersections:
                w, mu_plain = hap_pressure_inputs(env, info, i, False, theta_cfg)
                for t in THETAS:
                    _, mu_t = hap_pressure_inputs(env, info, i, True, t)
                    if any(mu_t[m] < mu_plain[m] for m in mu_plain):
                        engaged[t] += 1
                        if t == theta_cfg:
                            phases = {str(p): movs for p, movs in enumerate(env.phases[i])}
                            mask = info["action_masks"][i]
                            allowed = {k: v for k, v in phases.items() if mask[int(k)]}
                            cur = info["current_phase"][i]
                            current_key = str(cur) if mask[cur] else None
                            if (greedy_phase(allowed, mu_t, w, current=current_key)
                                    != greedy_phase(allowed, mu_plain, w, current=current_key)):
                                disagree += 1
                n_dec += 1
            actions = ctrl.act(obs, info)
            obs, _, truncated, info = env.step(actions)
        trips = env.completed_trips()
        m = metrics.compute(trips, env.true_queue_history(), fleet, cfg, env.gmax_activation_rate(),
                            queue_veh_history=env.true_queue_veh_history())
        end = metrics.end_state(trips, env._sim_time, env.pending_count(), env.in_network_count(),
                                float(cfg["evaluation"]["deadlock_window_s"]))
        sim_end = float(env._sim_time)
        gridlock = 1.0 if env.pending_count() > 0 else 0.0
        inc = env.incident_state()
        spill = env.spillback_share()
    finally:
        env.close()
    arrivals = np.sort(np.array([t["arrive"] for t in trips], dtype=float))
    last = float(arrivals[-1]) if arrivals.size else float("nan")
    gaps = np.diff(np.concatenate([arrivals, [sim_end]])) if arrivals.size else np.array([sim_end])
    row = {"scenario": scenario, "condition": token, "seed": seed, "driver": driver, "eta": eta,
           "estimator": estimator, "weight_scheme": fleet.weight_scheme,
           "checkpoint": checkpoint or "",
           "att": m["att"], "att_ins": m["att_ins"], "aql": m["aql"], "aql_veh": m["aql_veh"], "tp": m["tp"],
           "awt": m["awt"], "pwd": m["pwd"], **{f"awt_{c}": m[f"awt_{c}"] for c in fleet.names},
           "n_completed": len(trips), "gridlock": gridlock, "sim_end_s": sim_end,
           "last_arrival_s": last, "max_arrival_gap_s": float(gaps.max()),
           "sa_disagree_frac": disagree / n_dec if n_dec else float("nan"), "n_decisions": n_dec,
           "spillback_share": spill}
    row.update(end)
    row.update({"incident_edge": inc["edge"], "incident_inserted_s": inc["inserted_s"],
                "incident_removed_s": inc["removed_s"]})
    for t in THETAS:
        row[f"engaged_theta{t:.2f}"] = engaged[t] / n_dec if n_dec else float("nan")
    return row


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
    ap.add_argument("--scenarios", nargs="+", choices=sorted(SCENARIO), default=["s1", "s2", "s3"])
    ap.add_argument("--seeds", type=int, nargs="+", default=list(range(7000, 7006)))
    ap.add_argument("--conditions", nargs="+",
                    default=["vc0.95", "vc1.05", "vc1.20", "vc1.35", "vc0.85+surge", "vc1.05+surge"])
    ap.add_argument("--drivers", nargs="+", choices=DRIVERS + LEARNED, default=DRIVERS)
    ap.add_argument("--eta", type=float, default=0.0, help="sensing noise (E4: 0.6, decision 0021)")
    ap.add_argument("--override", action="append", default=[], metavar="YAML",
                    help="config overlay (E4: the E1 CAS overlay), repeatable")
    ap.add_argument("--checkpoints-cas", nargs="+", default=[], help="HAPLight-RL checkpoints, one per training seed")
    ap.add_argument("--checkpoints-unconstrained", nargs="+", default=[],
                    help="HAPLight-RL-unconstrained checkpoints, one per training seed")
    ap.add_argument("--estimator", choices=["area", "count"], default="area",
                    help="queue estimator (E6); weights follow fleet.weight_scheme (overlay)")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    for tok in args.conditions:
        parse_condition(tok)

    cfg_path = ROOT / args.config
    cfg = load_config(cfg_path, args.override)
    ckpts = {"HAPLight-RL": args.checkpoints_cas, "HAPLight-RL-unconstrained": args.checkpoints_unconstrained}
    for d in args.drivers:
        if d in LEARNED and not ckpts[d]:
            raise SystemExit(f"driver {d} needs --checkpoints-{'cas' if d == 'HAPLight-RL' else 'unconstrained'}")
    if float(cfg["hap"]["storage_aware_theta"]) not in THETAS:
        raise SystemExit("hap.storage_aware_theta must be one of THETAS for the disagreement count")
    out = Path(args.out)
    if (out / "episodes.csv").exists():
        raise SystemExit(f"{out}/episodes.csv exists; refusing to overwrite")
    out.mkdir(parents=True, exist_ok=True)

    levels, route_check = {}, {}
    for sc in args.scenarios:
        _, name = SCENARIO[sc]
        ref_dir, _ = build_level(sc, "vc0.85", cfg, cfg_path, out / "nets")
        prod = (ROOT / "nets" / name / f"{name}.rou.xml").read_bytes()
        route_check[sc] = prod == (ref_dir / f"{name}.rou.xml").read_bytes()
        for tok in args.conditions:
            net_dir, scale = build_level(sc, tok, cfg, cfg_path, out / "nets")
            levels[(sc, tok)] = (str(net_dir), scale)
    print(f"route check at v/c 0.85 vs production: {route_check}", flush=True)
    if not all(route_check.values()):
        raise SystemExit("the v/c 0.85 build differs from the production nets; stop")

    vm = psutil.virtual_memory()
    manifest = {
        "script": "scripts/deadlock_pilot.py",
        "started_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "revision": _revision(), "config_sha256": hashlib.sha256(cfg_path.read_bytes()).hexdigest(),
        "args": vars(args), "provenance": provenance(cfg_path, args.override),
        "levels": {f"{k[0]}_{k[1]}": {"net_dir": v[0], "scale": v[1]} for k, v in levels.items()},
        "vc085_routes_identical_to_production": route_check,
        "surge": cfg["demand"]["surge"], "incident": cfg.get("stress", {}).get("incident"),
        "thetas": THETAS,
        "storage_aware_theta": cfg["hap"]["storage_aware_theta"],
        "deadlock_window_s": cfg["evaluation"]["deadlock_window_s"],
        "packages": {p: metadata.version(p) for p in PACKAGES}, "host": platform.node(),
        "cpu_logical": psutil.cpu_count(), "ram_total_gb": round(vm.total / 2**30, 2),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))

    def ck(d: str, k: int) -> str | None:
        return ckpts[d][k % len(ckpts[d])] if d in LEARNED else None

    jobs = [(sc, tok, levels[(sc, tok)][0], seed, d, cfg, args.eta, ck(d, k), args.estimator) for sc in args.scenarios
            for tok in args.conditions for k, seed in enumerate(args.seeds) for d in args.drivers]
    print(f"{len(jobs)} episodes, {args.workers} workers -> {out}", flush=True)
    t0 = time.time()
    ctx = mp.get_context("spawn")
    rows = []
    n_workers = min(args.workers, len(jobs))
    with ctx.Pool(processes=n_workers, maxtasksperchild=1) as pool:
        for k, row in enumerate(pool.imap_unordered(_run_star, jobs, chunksize=1), 1):
            rows.append(row)
            pd.DataFrame(rows).to_csv(out / "episodes_partial.csv", index=False)
            print(f"[{k}/{len(jobs)}] {row['scenario']} {row['condition']} {row['driver']} s{row['seed']}: "
                  f"deadlock={row['deadlock']:.0f} unserved={row['unserved_end']:.0f} "
                  f"att={row['att']:.1f} {time.time() - t0:.0f}s", flush=True)
    episodes = pd.DataFrame(rows).sort_values(["scenario", "condition", "driver", "seed"])
    episodes.to_csv(out / "episodes.csv", index=False)
    (out / "episodes_partial.csv").unlink()
    manifest["total_wall_s"] = round(time.time() - t0, 1)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    cols = ["deadlock", "unserved_demand", "att", "aql", "engaged_theta0.15", "sa_disagree_frac"]
    print(episodes.groupby(["scenario", "condition", "driver"])[cols].mean().round(3).to_string())
    print(f"total wall {manifest['total_wall_s']:.0f} s; outputs in {out}")
    return 0


def _run_star(job):
    return run_episode(*job)


if __name__ == "__main__":
    raise SystemExit(main())
