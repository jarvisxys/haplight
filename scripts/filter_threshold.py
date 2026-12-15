"""
E0: seed sensitivity of the v2 safety-filter threshold B (now an ablation; CAS is
primary). B = P90 of the greedy-HAP trigger statistic from one nominal episode
(src.safety_filter.calibrate_threshold); the production scripts compute it with
seed 0 at run time, so E0 checks how much it moves across seeds. Every
calibration episode runs in its own fresh process.

Usage
-----
  uv run python -m scripts.filter_threshold --seeds 0 1 2 3 4 --workers 10 --out results/e0/filter_B.json
"""
from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import sys
from pathlib import Path

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.hap import Fleet
from src.safety_filter import calibrate_threshold

SCENARIO_NET = {"s1": "arterial5", "s2": "grid4x4"}


def job(scenario: str, seed: int, percentile: float, cfg: dict) -> dict:
    fleet = Fleet.from_config(cfg)
    B = calibrate_threshold(str(ROOT / "nets" / SCENARIO_NET[scenario]), cfg, fleet,
                            percentile=percentile, seed=seed)
    return {"scenario": scenario, "seed": seed, "percentile": percentile, "B": B}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--scenarios", nargs="+", choices=sorted(SCENARIO_NET), default=["s1", "s2"])
    ap.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2, 3, 4])
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    cfg = yaml.safe_load((ROOT / args.config).read_text())
    pct = cfg["rl"]["filter"]["threshold_percentile"]
    jobs = [(sc, sd, pct, cfg) for sc in args.scenarios for sd in args.seeds]
    ctx = mp.get_context("spawn")
    n_workers = max(1, min(args.workers, len(jobs)))
    with ctx.Pool(processes=n_workers, maxtasksperchild=1) as pool:
        rows = pool.starmap(job, jobs, chunksize=1)
    summary = {}
    for sc in args.scenarios:
        b = np.array([r["B"] for r in rows if r["scenario"] == sc])
        summary[sc] = {"seed0": float(b[0]), "mean": float(b.mean()), "sd": float(b.std(ddof=1)) if len(b) > 1 else 0.0,
                       "cv_pct": float(100 * b.std(ddof=1) / b.mean()) if len(b) > 1 and b.mean() else 0.0,
                       "min": float(b.min()), "max": float(b.max())}
        print(f"{sc}: B per seed {np.round(b, 3).tolist()}  CV {summary[sc]['cv_pct']:.1f}%")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"percentile": pct, "rows": rows, "summary": summary}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
