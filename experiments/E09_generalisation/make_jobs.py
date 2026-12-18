"""
E9 part A job list (prereg_DRAFT.md): zero-shot transfer of E1's S1- and S2-trained
HAPLight-RL (CAS) policies to S3. Evaluation only; run after E1's main training.

    uv run python experiments/E09_generalisation/make_jobs.py

One job per (source scenario, E1 training seed): evaluate_policy on S3 with the source's
checkpoint, E1's CAS overlay and E1's test seeds 2000-2029 at eta 0 and 0.6. The comparators
(GreedyHAP, MaxPressure as the stranded-demand anchor, the S3-trained HAPLight-RL) come from
E1's S3 evaluation files on the same seeds. The training-seed-0 job of each source also runs
GreedyHAP and MaxPressure, so analysis.py can check that its classical episodes equal E1's
exactly (same pipeline) before it pairs across files. Part B (unseen demand) reads E4's
episodes and needs no jobs. Writes jobs.tsv (name, command; for scripts/server/queue.sh) and
manifest.json for analysis.py. Paths are the server's.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CAS = "experiments/E05_cas_grid/cas_c6.yaml"      # decision 0020, as E1's evaluation
RUNS_E01 = "/scratch/user6/haplight/runs/E01"
RUNS = "/scratch/user6/haplight/runs/E09"
SOURCES = ["s1", "s2"]
TARGET = "s3"
TRAIN_SEEDS = list(range(5))                       # E1's training seeds
TEST_SEEDS = list(range(2000, 2030))               # E1's test seeds (paired with E1's S3 file)
ETAS = "0 0.6"
N_WORKERS = 8
CHECK = ["GreedyHAP", "MaxPressure"]               # re-run once per source, checked against E1


def ck(out: str) -> str:
    return f"$(ls -d {out}/*/checkpoint.pt | tail -1)"


def build() -> tuple[list, dict]:
    jobs = []
    man = {"target": TARGET, "test_seeds": TEST_SEEDS, "train_seeds": TRAIN_SEEDS,
           "etas": ["0.0", "0.6"], "check_classical": CHECK,
           "e1_target": {str(s): f"E01/{TARGET}/seed{s}/evaluation.json" for s in TRAIN_SEEDS},
           "zero_shot": {}, "e4": {sc: f"E04/{sc}/episodes.csv" for sc in ("s1", "s2", "s3")}}
    for src in SOURCES:
        man["zero_shot"][src] = {}
        for s in TRAIN_SEEDS:
            only = ["HAPLight-RL"] + (CHECK if s == 0 else [])
            out = f"{RUNS}/{src}_to_{TARGET}/seed{s}/evaluation.json"
            jobs.append((f"e09_{src}_to_{TARGET}_s{s}",
                         f"uv run python -m scripts.evaluate_policy --scenario {TARGET} --override {CAS} "
                         f"--action-set cas --checkpoint {ck(f'{RUNS_E01}/{src}/seed{s}/haplight')} "
                         f"--only {' '.join(only)} --seeds {' '.join(map(str, TEST_SEEDS))} "
                         f"--etas {ETAS} --n-workers {N_WORKERS} --out {out}"))
            man["zero_shot"][src][str(s)] = f"E09/{src}_to_{TARGET}/seed{s}/evaluation.json"
    return jobs, man


def main() -> int:
    jobs, man = build()
    (HERE / "jobs.tsv").write_text("".join(f"{n}\t{c}\n" for n, c in jobs), encoding="utf-8", newline="\n")
    (HERE / "manifest.json").write_text(json.dumps(man, indent=2) + "\n", encoding="utf-8", newline="\n")
    n_ep = sum(len(TEST_SEEDS) * 2 * (3 if "GreedyHAP" in c else 1) for _, c in jobs)
    print(f"jobs.tsv: {len(jobs)} jobs, {n_ep} episodes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
