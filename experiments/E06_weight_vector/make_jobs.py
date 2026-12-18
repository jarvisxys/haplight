"""
E6 job list (prereg_DRAFT.md; H5, weight vector). No trained policy is needed.

    uv run python experiments/E06_weight_vector/make_jobs.py [--runs <root>] [--workers 8]

Part 2, per scenario (S1-S3), eta (0, 0.6) and arm (weights hcm/area x estimator
count/area): one scripts/deadlock_pilot.py run of GreedyHAP on seeds 4000-4029 at the
production demand vc0.85. The hcm arms also run MaxPressure: its logic reads only vehicle
counts and is weight-free (identical under both schemes in the smoke run), but the area
estimator draws from the same sensing random stream, so MaxPressure's noise realisation
depends on the estimator; each estimator therefore has its own anchor. The production arm
(hcm, area estimator) also runs FixedTime at eta 0 (senses nothing). Part 1 is one
scripts/calibrate.py run (5 seeds). Writes jobs.tsv (name, command; for scripts/server/queue.sh) and manifest.json for
analysis.py.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = "experiments/E06_weight_vector"
SCENARIOS = ["s1", "s2", "s3"]
ETAS = ["0.0", "0.6"]
WEIGHTS = ["hcm", "area"]
ESTIMATORS = ["count", "area"]
SEEDS = list(range(4000, 4030))
CONDITION = "vc0.85"
PRODUCTION = ("hcm", "area")


def build(runs: str, workers: int) -> tuple[list, dict]:
    jobs = [("e06_calibrate", f"uv run python scripts/calibrate.py --seeds 0 1 2 3 4 --workers {workers} "
                              f"--out {runs}/E06/calibration")]
    man = {"seeds": SEEDS, "condition": CONDITION, "calibration": "E06/calibration/calibration.json",
           "episodes": []}
    for sc in SCENARIOS:
        for eta in ETAS:
            for w in WEIGHTS:
                for e in ESTIMATORS:
                    drivers = ["GreedyHAP"]
                    if w == "hcm":
                        drivers.append("MaxPressure")
                    if (w, e) == PRODUCTION and eta == "0.0":
                        drivers.append("FixedTime")
                    ov = f" --override {EXP}/weights_area.yaml" if w == "area" else ""
                    rel = f"E06/{sc}/{w}_{e}_eta{eta}"
                    jobs.append((f"e06_{sc}_{w}_{e}_eta{eta}",
                                 f"uv run python -m scripts.deadlock_pilot --scenarios {sc} --conditions {CONDITION} "
                                 f"--drivers {' '.join(drivers)} --seeds {' '.join(map(str, SEEDS))} --eta {eta}"
                                 f"{ov} --estimator {e} --workers {workers} --out {runs}/{rel}"))
                    man["episodes"].append(f"{rel}/episodes.csv")
    return jobs, man


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="/scratch/user6/haplight/runs")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    jobs, man = build(args.runs, args.workers)
    (HERE / "jobs.tsv").write_text("".join(f"{n}\t{c}\n" for n, c in jobs), encoding="utf-8", newline="\n")
    (HERE / "manifest.json").write_text(json.dumps(man, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"jobs.tsv: {len(jobs)} jobs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
