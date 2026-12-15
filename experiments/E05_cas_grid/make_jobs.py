"""Writes jobs.tsv for scripts/server/queue.sh: one line per (arm, scenario, seed), training then
evaluation of the final checkpoint on the validation seeds (prereg.md). S2 first (longer runs)."""
from pathlib import Path

R = "/scratch/user6/haplight/runs/E05r"  # re-run on the protected nets (decision 0012/0013)
VAL = " ".join(str(s) for s in range(100, 120))
ARMS = {f"cas_c{c}": f"--action-set cas --override experiments/E05_cas_grid/cas_c{c}.yaml" for c in (0, 3, 6, 12, 25, 50)}
ARMS["none"] = "--action-set none"
lines = []
for sc in ("s2", "s1"):
    for seed in (0, 1, 2):
        for arm, extra in ARMS.items():
            out = f"{R}/{arm}"
            cmd = (f"uv run python -m scripts.train --scenario {sc} --seed {seed} --iterations 40 --n-envs 8 {extra} --out {out}"
                   f" && ck=$(ls -d {out}/{sc}_seed{seed}_*/checkpoint.pt | tail -1)"
                   f" && uv run python -m scripts.evaluate_policy --scenario {sc} --checkpoint $ck {extra}"
                   f" --seeds {VAL} --etas 0 0.6 --n-workers 8")
            lines.append(f"e05r_{arm}_{sc}_s{seed}\t{cmd}")
Path(__file__).with_name("jobs.tsv").write_text("\n".join(lines) + "\n", newline="\n")
print(len(lines), "jobs")
