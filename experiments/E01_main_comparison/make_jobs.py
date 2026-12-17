"""
E1 job lists (prereg_DRAFT.md), in three stages, each run after the previous one finishes:

  tune    equal tuning grid on S1: every learned method x 4 (lr, entropy) overlays, training
          seed 100 (used by no main run), then one evaluate_policy run per overlay on the
          validation seeds 100-119 at eta 0.6.
            uv run python experiments/E01_main_comparison/make_jobs.py tune --methods <passed G02>
  select  per method, the overlay with the lowest median ATT over the validation episodes;
          an episode that deadlocks or strands demand (throughput < 95 % of MaxPressure's on
          the same seed) counts as +inf. Writes selected.json.
            uv run python experiments/E01_main_comparison/make_jobs.py select <tune eval root>
  main    S1-S3 training at the selected overlays, seeds 0-4 (S3: baselines.learned_s3 only),
          the unconstrained policy for E4 (seeds 0-2), one evaluate_policy run per (scenario,
          training seed) on the test seeds 2000-2029 at eta 0 and 0.6, and the report-only S3
          run of the classical controllers at min green 20 s. Writes manifest.json for
          analysis.py.
            uv run python experiments/E01_main_comparison/make_jobs.py main

Numbers come from configs/default.yaml (budget, seeds, eta, the CAS overlay chosen in E5) or
from the overlays in this folder. Job files are TSV (name, command) for
scripts/server/queue.sh. Paths are the server's.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from src.config import load_config  # noqa: E402

EXP = "experiments/E01_main_comparison"
CAS = "experiments/E05_cas_grid/cas_c6.yaml"      # decision 0020
ITERATIONS = 42                                    # decision 0020 section 3, kept in 0021
N_ENVS = 8
RUNS = "/scratch/user6/haplight/runs/E01"
TUNE_SEED = 100
VALIDATION_SEEDS = list(range(100, 120))
TEST_SEEDS = list(range(2000, 2030))
TUNE_OVERLAYS = ["tune_lr1e-4_ent0.01", "tune_lr1e-4_ent0.003", "tune_lr3e-4_ent0.01", "tune_lr3e-4_ent0.003"]
MIN_TP_FRACTION = 0.95                             # stranded demand, decision 0021 item 4

# method key -> evaluate_policy display name
DISPLAY = {"haplight": "HAPLight-RL", "mplight": "MPLight", "presslight": "PressLight",
           "colight": "CoLight-variant (single-hop attn)", "advanced_mplight": "Advanced-MPLight",
           "ippo": "IPPO", "com_mp": "Com-MP"}
S3_KEYS = {"haplight_rl": "haplight"}              # config's learned_s3 names -> keys here
ADD = ["CABP", "FixedTime-mean", "SOTL", "EfficientMP", "AdvancedMP"]


def train_cmd(key: str, scenario: str, seed: int, overlay: str, out: str, action_set: str = "cas") -> str:
    common = f"--scenario {scenario} --seed {seed} --iterations {ITERATIONS} --n-envs {N_ENVS} --override {EXP}/{overlay}.yaml"
    if key == "haplight":
        cas = f" --override {CAS}" if action_set == "cas" else ""
        return f"uv run python -m scripts.train {common} --action-set {action_set}{cas} --out {out}"
    if key == "com_mp":
        return f"uv run python -m scripts.train_com_mp {common} --out {out}"
    return f"uv run python -m scripts.train_baseline --baseline {key} {common} --skip-eval --out {out}"


def ck(out: str) -> str:
    return f"$(ls -d {out}/*/checkpoint.pt | tail -1)"


def eval_cmd(scenario: str, ckpts: dict, seeds: list, etas: str, out: str, overrides: str = "") -> str:
    bcs = " ".join(f"--baseline-checkpoint {k}={ck(v)}" for k, v in ckpts.items() if k != "haplight")
    adds = " ".join(f"--add-controller {a}" for a in ADD)
    return (f"uv run python -m scripts.evaluate_policy --scenario {scenario} --override {CAS}{overrides} "
            f"--action-set cas --checkpoint {ck(ckpts['haplight'])} {bcs} {adds} "
            f"--seeds {' '.join(map(str, seeds))} --etas {etas} --n-workers {N_ENVS} --out {out}")


def write(name: str, rows: list) -> None:
    (HERE / name).write_text("".join(f"{n}\t{c}\n" for n, c in rows), encoding="utf-8", newline="\n")
    print(f"{name}: {len(rows)} jobs")


def stage_tune(methods: list) -> None:
    if "haplight" not in methods:
        methods = ["haplight"] + methods
    train, evals = [], []
    for ov in TUNE_OVERLAYS:
        outs = {}
        for key in methods:
            out = f"{RUNS}/tune/{ov}/{key}"
            outs[key] = out
            train.append((f"e01_{ov}_{key}", train_cmd(key, "s1", TUNE_SEED, ov, out)))
        evals.append((f"e01_eval_{ov}",
                      eval_cmd("s1", outs, VALIDATION_SEEDS, "0.6", f"{RUNS}/tune/{ov}/evaluation.json")))
    write("jobs_tune.tsv", train)
    write("jobs_tune_eval.tsv", evals)
    (HERE / "tune_methods.json").write_text(json.dumps(methods, indent=2) + "\n", encoding="utf-8", newline="\n")


def failed(m: dict, anchor: dict, k: int) -> bool:
    """Deadlock, or stranded demand against MaxPressure on the same seed (0021 item 4)."""
    return bool(m["deadlock"][k]) or m["tp"][k] < MIN_TP_FRACTION * anchor["tp"][k]


def select_score(raw: dict, name: str) -> float:
    m, a = raw[name], raw["MaxPressure"]
    vals = [math.inf if failed(m, a, k) else m["att"][k] for k in range(len(m["att"]))]
    return float(np.median(vals))


def stage_select(root: Path) -> None:
    methods = json.loads((HERE / "tune_methods.json").read_text(encoding="utf-8"))
    scores = {}
    for ov in TUNE_OVERLAYS:
        ev = json.loads((root / ov / "evaluation.json").read_text(encoding="utf-8"))
        assert ev["seeds"] == VALIDATION_SEEDS, ev["seeds"]
        raw = ev["raw"]["0.6"]
        for key in methods:
            scores.setdefault(key, {})[ov] = select_score(raw, DISPLAY[key])
    # Ties (equal medians, e.g. all +inf) go to the config default (lr 3e-4, entropy 0.01),
    # then to the order of TUNE_OVERLAYS.
    order = ["tune_lr3e-4_ent0.01"] + [o for o in TUNE_OVERLAYS if o != "tune_lr3e-4_ent0.01"]
    chosen = {k: min(order, key=lambda o: (v[o], order.index(o))) for k, v in scores.items()}
    out = {"rule": "lowest median validation ATT at eta 0.6; deadlock or stranded = +inf",
           "scores": scores, "selected": chosen}
    (HERE / "selected.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")
    for k, o in chosen.items():
        print(f"{k:18s} {o:24s} " + "  ".join(f"{x}: {scores[k][x]:.1f}" for x in TUNE_OVERLAYS))


def stage_main() -> None:
    cfg = load_config(str(ROOT / "configs" / "default.yaml"))
    sel = json.loads((HERE / "selected.json").read_text(encoding="utf-8"))["selected"]
    seeds = list(cfg["evaluation"]["seeds"])
    s3 = [S3_KEYS.get(k, k) for k in cfg["baselines"]["learned_s3"]]
    per_scenario = {"s1": list(sel), "s2": list(sel), "s3": [k for k in sel if k in s3]}
    train, evals, manifest = [], [], {"test_seeds": TEST_SEEDS, "scenarios": {}}
    for sc, keys in per_scenario.items():
        man = manifest["scenarios"][sc] = {"evaluations": {}, "train_logs": {}}
        for seed in seeds:
            outs = {}
            for key in keys:
                out = f"{RUNS}/{sc}/seed{seed}/{key}"
                outs[key] = out
                train.append((f"e01_{sc}_s{seed}_{key}", train_cmd(key, sc, seed, sel[key], out)))
                man["train_logs"].setdefault(DISPLAY[key], []).append(f"{sc}/seed{seed}/{key}/*/train_log.csv")
            ev = f"{RUNS}/{sc}/seed{seed}/evaluation.json"
            evals.append((f"e01_eval_{sc}_s{seed}", eval_cmd(sc, outs, TEST_SEEDS, "0 0.6", ev)))
            man["evaluations"][str(seed)] = f"{sc}/seed{seed}/evaluation.json"
        for seed in (0, 1, 2):  # unconstrained policy for E4 (0021 item 6), not an E1 column
            out = f"{RUNS}/{sc}/unconstrained/seed{seed}"
            train.append((f"e01_{sc}_s{seed}_unconstrained",
                          train_cmd("haplight", sc, seed, sel["haplight"], out, action_set="none")))
    # Report-only S3 run (0021 item 5): classical controllers at min green 20 s. The policy
    # columns in this file are not reported (trained at min green 10 s).
    outs = {k: f"{RUNS}/s3/seed0/{k}" for k in per_scenario["s3"]}
    evals.append(("e01_eval_s3_mingreen20",
                  eval_cmd("s3", outs, TEST_SEEDS, "0.6", f"{RUNS}/s3/mingreen20/evaluation.json",
                           overrides=f" --override {EXP}/min_green_20.yaml")))
    manifest["s3_mingreen20"] = "s3/mingreen20/evaluation.json"
    write("jobs_train.tsv", train)
    write("jobs_eval.tsv", evals)
    (HERE / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="stage", required=True)
    t = sub.add_parser("tune")
    t.add_argument("--methods", nargs="+", required=True, choices=sorted(DISPLAY),
                   help="learned methods that passed G02 (HAPLight-RL is always added)")
    s = sub.add_parser("select")
    s.add_argument("root", type=Path, help="the pulled tune folder (holds <overlay>/evaluation.json)")
    sub.add_parser("main")
    args = ap.parse_args()
    if args.stage == "tune":
        stage_tune(args.methods)
    elif args.stage == "select":
        stage_select(args.root)
    else:
        stage_main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
