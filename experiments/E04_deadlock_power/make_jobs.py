"""
E4 job list (prereg_DRAFT.md, decisions 0016, 0018, 0019, 0021). Run after E1's training:
the learned drivers load E1's checkpoints (CAS policy: training seeds 0-4; unconstrained:
seeds 0-2). One scripts/deadlock_pilot.py run per scenario (checkpoints are per scenario):
cells v/c 0.95, 1.05 and 1.05 + the 15-min surge (`demand.surge`; the config's surge
test level `scale_surge` is v/c ~1.05), seeds 9000-9099 (n = 100, 0021), eta 0.6, the E1
CAS overlay, 7 methods paired on seed. Seed k uses checkpoint k mod (number of seeds).

  uv run python experiments/E04_deadlock_power/make_jobs.py
"""
from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent
CAS = "experiments/E05_cas_grid/cas_c6.yaml"       # decision 0020
E1 = "/scratch/user6/haplight/runs/E01"
OUT = "/scratch/user6/haplight/runs/E04"
CELLS = ["vc0.95", "vc1.05", "vc1.05+surge"]
SEEDS = range(9000, 9100)
CAS_SEEDS = range(5)                                # E1 training seeds (0021 item 2)
UNC_SEEDS = range(3)                                # unconstrained policy (0021 item 6)
DRIVERS = ["FixedTime", "MaxPressure", "GreedyHAP", "GreedyHAP-SA", "CABP",
           "HAPLight-RL", "HAPLight-RL-unconstrained"]
WORKERS = 8


def main() -> int:
    rows = []
    for sc in ("s1", "s2", "s3"):
        cas = " ".join(f"$(ls -d {E1}/{sc}/seed{s}/haplight/*/checkpoint.pt | tail -1)" for s in CAS_SEEDS)
        unc = " ".join(f"$(ls -d {E1}/{sc}/unconstrained/seed{s}/*/checkpoint.pt | tail -1)" for s in UNC_SEEDS)
        cmd = (f"uv run python -m scripts.deadlock_pilot --scenarios {sc} --conditions {' '.join(CELLS)} "
               f"--seeds {' '.join(map(str, SEEDS))} --drivers {' '.join(DRIVERS)} --eta 0.6 "
               f"--override {CAS} --checkpoints-cas {cas} --checkpoints-unconstrained {unc} "
               f"--workers {WORKERS} --out {OUT}/{sc}")
        rows.append((f"e04_{sc}", cmd))
    (HERE / "jobs.tsv").write_text("".join(f"{n}\t{c}\n" for n, c in rows), encoding="utf-8", newline="\n")
    n = len(CELLS) * len(SEEDS) * len(DRIVERS)
    print(f"jobs.tsv: {len(rows)} jobs, {n} episodes each, {3 * n} in all")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
