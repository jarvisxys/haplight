"""Writes the job list for scripts/server/queue.sh: one line per (arm, scenario, seed), training then
evaluation of the final checkpoint on the validation seeds (prereg.md). S2 first (longer runs).

Default: the E5r grid (jobs.tsv, 40 iterations, all 7 arms, runs/E05r).
Re-check at the E1 budget (prereg amendment 2, decision 0020):
  python experiments/E05_cas_grid/make_jobs.py --iterations 42 --arms cas_c3 cas_c6 cas_c12 \\
      --name e05k --out-file jobs_recheck.tsv
"""
import argparse
from pathlib import Path

ALL = {f"cas_c{c}": f"--action-set cas --override experiments/E05_cas_grid/cas_c{c}.yaml" for c in (0, 3, 6, 12, 25, 50)}
ALL["none"] = "--action-set none"
VAL = " ".join(str(s) for s in range(100, 120))

ap = argparse.ArgumentParser()
ap.add_argument("--iterations", type=int, default=40)
ap.add_argument("--arms", nargs="+", choices=list(ALL), default=list(ALL))
ap.add_argument("--name", default="e05r", help="job-name prefix; outputs under runs/<NAME upper-cased>")
ap.add_argument("--out-file", default="jobs.tsv")
args = ap.parse_args()

R = f"/scratch/user6/haplight/runs/{args.name[:1].upper() + args.name[1:]}"  # e05r -> E05r (decision 0012/0013)
lines = []
for sc in ("s2", "s1"):
    for seed in (0, 1, 2):
        for arm in args.arms:
            extra = ALL[arm]
            out = f"{R}/{arm}"
            cmd = (f"uv run python -m scripts.train --scenario {sc} --seed {seed} --iterations {args.iterations} --n-envs 8 {extra} --out {out}"
                   f" && ck=$(ls -d {out}/{sc}_seed{seed}_*/checkpoint.pt | tail -1)"
                   f" && uv run python -m scripts.evaluate_policy --scenario {sc} --checkpoint $ck {extra}"
                   f" --seeds {VAL} --etas 0 0.6 --n-workers 8")
            lines.append(f"{args.name}_{arm}_{sc}_s{seed}\t{cmd}")
Path(__file__).with_name(args.out_file).write_text("\n".join(lines) + "\n", newline="\n")
print(len(lines), "jobs")
