"""Writes the G02 job files for scripts/server/queue.sh and the analysis manifest.

  uv run python experiments/G02_fidelity_gate/make_jobs.py --iterations N --cas-overlay <E1 C overlay>

Both arguments are required on purpose: the iteration budget is the plan's
max(40, 2.5 x post-fix knee) and the CAS operating point is E5's choice, so
no job list exists before the E5 decision record (prereg_DRAFT.md).

jobs_train.tsv: one training run per (map, learned method), seed 0, the study's
own settings under the RESCO overlay. jobs_eval.tsv: one evaluate_policy run per
map over the held-out files 1301-1320 (seeds 0-19, resco_eval.yaml), eta 0,
--tripinfo-delay, every trained checkpoint plus the classical anchors. Run
jobs_eval.tsv only after jobs_train.tsv has finished (queue.sh has no
dependencies). manifest.json (globs relative to the run root) feeds analysis.py.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = "/scratch/user6/haplight"
R = f"{BASE}/runs/G02"
MAPS = ("grid4x4", "arterial4x4")
EXP = "experiments/G02_fidelity_gate"
# evaluate_policy --baseline-checkpoint key -> display name (gate.json keys)
BASELINES = {"mplight": "MPLight", "presslight": "PressLight", "colight": "CoLight-variant (single-hop attn)",
             "advanced_mplight": "Advanced-MPLight", "ippo": "IPPO", "com_mp": "Com-MP"}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--iterations", type=int, required=True)
    ap.add_argument("--cas-overlay", required=True, help="the E5-chosen overlay, e.g. experiments/E05_cas_grid/cas_c6.yaml")
    ap.add_argument("--n-envs", type=int, default=8)
    args = ap.parse_args()
    if args.iterations < 40:
        raise SystemExit("the plan's budget is max(40, 2.5 x knee): at least 40")
    if not (HERE.parents[1] / args.cas_overlay).exists():
        raise SystemExit(f"{args.cas_overlay} not found (path relative to the repository root)")

    train, evals, manifest = [], [], {}
    for m in MAPS:
        net = f"{BASE}/datasets/resco/run/{m}"
        common = f"--seed 0 --net-dir {net} --override {EXP}/resco_{m}.yaml --iterations {args.iterations} --n-envs {args.n_envs}"
        out = lambda k: f"{R}/{m}/train/{k}"  # noqa: E731
        for key in BASELINES:
            if key == "com_mp":
                cmd = f"uv run python -m scripts.train_com_mp {common} --out {out(key)}"
            else:
                cmd = f"uv run python -m scripts.train_baseline --baseline {key} {common} --skip-eval --out {out(key)}"
            train.append((f"g02_{m}_{key}", cmd))
        train.append((f"g02_{m}_haplight",
                      f"uv run python -m scripts.train {common} --action-set cas --override {args.cas_overlay} "
                      f"--out {out('haplight')}"))
        ck = lambda k: f"$(ls -d {out(k)}/*/checkpoint.pt | tail -1)"  # noqa: E731
        bcs = " ".join(f"--baseline-checkpoint {k}={ck(k)}" for k in BASELINES)
        seeds = " ".join(str(s) for s in range(20))
        evals.append((f"g02_{m}_eval",
                      f"uv run python -m scripts.evaluate_policy --net-dir {net} --override {EXP}/resco_{m}.yaml "
                      f"--override {EXP}/resco_eval.yaml --override {args.cas_overlay} --action-set cas "
                      f"--checkpoint {ck('haplight')} {bcs} --add-controller CABP --add-controller SOTL "
                      f"--seeds {seeds} --etas 0 --tripinfo-delay --n-workers 8 --out {R}/{m}/evaluation.json"))
        logs = {name: f"{m}/train/{k}/*/train_log.csv" for k, name in BASELINES.items()}
        logs["HAPLight-RL"] = f"{m}/train/haplight/*/train_log.csv"
        manifest[m] = {"evaluation": f"{m}/evaluation.json", "train_logs": logs}

    for name, rows in (("jobs_train.tsv", train), ("jobs_eval.tsv", evals)):
        (HERE / name).write_text("".join(f"{n}\t{c}\n" for n, c in rows), newline="\n")
    (HERE / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", newline="\n")
    print(f"{len(train)} training jobs, {len(evals)} evaluation jobs; manifest.json for analysis.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
