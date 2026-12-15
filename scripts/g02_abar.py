"""
G02: per-movement a_bar for a benchmark net (RESCO), by the study's own
commissioning procedure (scripts/calibrate_estimator.py): GreedyHAP episodes
with the clean count channel, a_bar_m = fleet.a_bar_for(observed class mix).
RESCO traffic is one vehicle type (mapped to `car`), so every movement should
come out at the car's a_bar; the script checks that and reports it.

The file is written into the benchmark's net directory (data, not the
repository), where src/env.py loads it, and a copy with the run details goes
to --out.

    python -m scripts.g02_abar --net-dir D:/haplight-data/datasets/resco/run/grid4x4 \
        --override experiments/G02_fidelity_gate/resco_grid4x4.yaml --seeds 0 1 2 --out results/g02/abar_grid4x4
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def abar_job(net_dir: str, cfg: dict, seed: int) -> dict:
    sys.path.insert(0, str(ROOT))
    import pyarrow  # noqa: F401  (before libsumo)

    from scripts.calibrate_estimator import run_count_episode_and_calibrate
    from src.hap import Fleet

    m, a_bar_m = run_count_episode_and_calibrate(Path(net_dir), cfg, Fleet.from_config(cfg), seed=seed)
    return {"seed": seed, "metrics": m, "a_bar_m": a_bar_m}


def main() -> int:
    from src.config import load_config, provenance
    from src.hap import Fleet

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--override", action="append", default=[], metavar="YAML")
    ap.add_argument("--net-dir", required=True)
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    cfg = load_config(args.config, args.override)
    fleet = Fleet.from_config(cfg)
    jobs = [(args.net_dir, cfg, s) for s in args.seeds]
    ctx = mp.get_context("spawn")
    n_workers = max(1, min(args.workers, len(jobs)))
    with ctx.Pool(processes=n_workers, maxtasksperchild=1) as pool:
        rows = pool.starmap(abar_job, jobs, chunksize=1)

    # Pool the classified counts over seeds the way one longer count would:
    # each seed's a_bar_m is a ratio, so average them (all equal for one class).
    mvs = sorted({mv for r in rows for mv in r["a_bar_m"]})
    a_bar = {mv: sum(r["a_bar_m"][mv] for r in rows if mv in r["a_bar_m"])
             / sum(1 for r in rows if mv in r["a_bar_m"]) for mv in mvs}
    car = fleet.a_bar_for({"car": 1.0})
    spread = max(abs(v - car) for v in a_bar.values()) if a_bar else float("nan")
    print(f"{len(a_bar)} movements; car a_bar {car:.4f}; max |a_bar_m - car| = {spread:.2e}")
    for r in rows:
        print(f"seed {r['seed']}: {r['metrics']}")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "a_bar_per_movement.json").write_text(json.dumps(a_bar, indent=2))
    (out / "report.json").write_text(json.dumps({
        "net_dir": args.net_dir, "seeds": args.seeds, "car_a_bar": car, "max_abs_dev": spread,
        "episodes": [{"seed": r["seed"], **r["metrics"]} for r in rows],
        **provenance(args.config, args.override)}, indent=2))
    target = Path(args.net_dir) / "a_bar_per_movement.json"
    target.write_text(json.dumps(a_bar, indent=2))
    print(f"Written {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
