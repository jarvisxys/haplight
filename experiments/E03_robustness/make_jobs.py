"""
E3 job list (prereg_DRAFT.md): evaluation only, on E1's checkpoints. Run after E1's main
training has finished and its manifest.json exists.

    uv run python experiments/E03_robustness/make_jobs.py [--learned-seeds 3]

Per scenario (S2, S3) and sensing kernel (synthetic, RT-DETRv2-X, YOLOv11-X):
  - one job for the classical methods that sense (MaxPressure, GreedyHAP, GreedyHAP-SA,
    CABP); they have no training seed, so they run once;
  - one job per E1 training seed for HAPLight-RL (CAS) and, on the first --learned-seeds
    training seeds, the learned baselines E1 trained on that scenario.
FixedTime senses nothing, so its curve is flat by construction: it runs once per scenario
at eta 0 as the reference line.

eta grid: sensing.eval_eta_grid. eta = 0 is the same condition under every kernel, so it
runs only with the synthetic kernel and the measured kernels start at the next grid point.
Test seeds 3000-3019 (evaluation.robustness_episodes_per_seed). Writes jobs.tsv (name,
command; for scripts/server/queue.sh) and manifest.json for analysis.py. Paths are the
server's.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from src.config import load_config  # noqa: E402

EXP = "experiments/E03_robustness"
E01 = ROOT / "experiments" / "E01_main_comparison"
CAS = "experiments/E05_cas_grid/cas_c6.yaml"      # decision 0020
RUNS_E01 = "/scratch/user6/haplight/runs/E01"
RUNS = "/scratch/user6/haplight/runs/E03"
TEST_SEED0 = 3000
N_WORKERS = 8
SCENARIOS = ["s2", "s3"]
KERNELS = {"synthetic": "", "rtdetr": f" --override {EXP}/kernel_rtdetr.yaml",
           "yolo": f" --override {EXP}/kernel_yolo.yaml"}
CLASSICAL = ["MaxPressure", "GreedyHAP", "GreedyHAP-SA", "CABP"]
DISPLAY = {"mplight": "MPLight", "presslight": "PressLight",
           "colight": "CoLight-variant (single-hop attn)", "advanced_mplight": "Advanced-MPLight",
           "ippo": "IPPO", "com_mp": "Com-MP"}


def ck(out: str) -> str:
    return f"$(ls -d {out}/*/checkpoint.pt | tail -1)"


def cmd(sc: str, kernel: str, policy_seed: int, only: list, etas: list, seeds: list, out: str,
        baselines: dict | None = None, add_cabp: bool = False) -> str:
    bcs = "".join(f" --baseline-checkpoint {k}={ck(v)}" for k, v in (baselines or {}).items())
    only_s = " ".join(f"'{n}'" if " " in n else n for n in only)
    return (f"uv run python -m scripts.evaluate_policy --scenario {sc} --override {CAS}{KERNELS[kernel]} "
            f"--action-set cas --checkpoint {ck(f'{RUNS_E01}/{sc}/seed{policy_seed}/haplight')}{bcs}"
            f"{' --add-controller CABP' if add_cabp else ''} --only {only_s} "
            f"--seeds {' '.join(map(str, seeds))} --etas {' '.join(f'{e:g}' for e in etas)} "
            f"--n-workers {N_WORKERS} --out {out}")


def build(cfg: dict, e01_manifest: dict, learned_seeds: int) -> tuple[list, dict]:
    grid = [float(e) for e in cfg["sensing"]["eval_eta_grid"]]
    assert grid[0] == 0.0, grid
    seeds = list(range(TEST_SEED0, TEST_SEED0 + int(cfg["evaluation"]["robustness_episodes_per_seed"])))
    train_seeds = list(cfg["evaluation"]["seeds"])
    jobs, man = [], {"test_seeds": seeds, "eta_grid": grid, "classical": CLASSICAL,
                     "train_seeds": train_seeds, "learned_seeds": train_seeds[:learned_seeds],
                     "scenarios": {}}
    for sc in SCENARIOS:
        learned = [k for k in DISPLAY
                   if DISPLAY[k] in e01_manifest["scenarios"][sc]["train_logs"]]
        m = man["scenarios"][sc] = {"learned": [DISPLAY[k] for k in learned], "fixedtime": None,
                                    "kernels": {}}
        out = f"{sc}/fixedtime.json"
        jobs.append((f"e03_{sc}_fixedtime", cmd(sc, "synthetic", train_seeds[0], ["FixedTime"], [0.0],
                                                seeds, f"{RUNS}/{out}")))
        m["fixedtime"] = out
        for kernel in KERNELS:
            etas = grid if kernel == "synthetic" else grid[1:]
            km = m["kernels"][kernel] = {"etas": etas, "classical": None, "policy": {}}
            out = f"{sc}/{kernel}/classical.json"
            jobs.append((f"e03_{sc}_{kernel}_classical",
                         cmd(sc, kernel, train_seeds[0], CLASSICAL, etas, seeds, f"{RUNS}/{out}", add_cabp=True)))
            km["classical"] = out
            for i, ts in enumerate(train_seeds):
                use = learned if i < learned_seeds else []
                bl = {k: f"{RUNS_E01}/{sc}/seed{ts}/{k}" for k in use}
                out = f"{sc}/{kernel}/seed{ts}.json"
                jobs.append((f"e03_{sc}_{kernel}_s{ts}",
                             cmd(sc, kernel, ts, ["HAPLight-RL"] + [DISPLAY[k] for k in use], etas, seeds,
                                 f"{RUNS}/{out}", baselines=bl)))
                km["policy"][str(ts)] = out
    return jobs, man


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--learned-seeds", type=int, default=3,
                    help="training seeds on which the learned baselines are evaluated (secondary)")
    args = ap.parse_args()
    cfg = load_config(str(ROOT / "configs" / "default.yaml"))
    e01 = json.loads((E01 / "manifest.json").read_text(encoding="utf-8"))
    jobs, man = build(cfg, e01, args.learned_seeds)
    (HERE / "jobs.tsv").write_text("".join(f"{n}\t{c}\n" for n, c in jobs), encoding="utf-8", newline="\n")
    (HERE / "manifest.json").write_text(json.dumps(man, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"jobs.tsv: {len(jobs)} jobs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
