"""
E5 ablations (prereg_DRAFT.md): job lists. Run after E1's tuning stage (needs
experiments/E01_main_comparison/selected.json); the training can run beside E1's main stage,
the evaluations after it (they reuse E1's S2 HAPLight-RL runs as the full method and E1's
unconstrained S2 runs as the "no action set" arm).

    uv run python experiments/E05_ablations/make_jobs.py

S2, training seeds 0-2 (plan: 3 seeds; cut order: 2), E1's budget, tuning overlay and CAS
overlay; each variant changes one thing:
  filter    the v2 safety filter instead of the CAS (--action-set filter)
  sa_off    CAS without storage-aware pressure (rl.cas.storage_aware false)
  nbr_off   no neighbour features (rl.obs.n_neighbours 0)
  dr_off    no domain randomisation: trained at eta = 0 (sensing.train_eta_range [0, 0])
  csw0      no switching cost in the reward (rl.reward.c_switch 0)
  none      no action set (E1's unconstrained runs; evaluated here)
Evaluation: E1's test seeds 2000-2029 at eta 0 and 0.6, HAPLight-RL column only; the full
method and the classical columns come from E1's S2 evaluation files on the same seeds.
Writes jobs_train.tsv, jobs_eval.tsv and manifest.json.
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
E01 = ROOT / "experiments" / "E01_main_comparison"
EXP = "experiments/E05_ablations"
E01_EXP = "experiments/E01_main_comparison"
CAS = "experiments/E05_cas_grid/cas_c6.yaml"      # decision 0020
ITERATIONS = 42                                    # as E1 (decision 0020/0021)
N_ENVS = 8
RUNS_E01 = "/scratch/user6/haplight/runs/E01"
RUNS = "/scratch/user6/haplight/runs/E05A"
SCENARIO = "s2"
SEEDS = [0, 1, 2]
TEST_SEEDS = list(range(2000, 2030))               # E1's test seeds (paired with E1's episodes)
# variant -> (action set, overlay file or None); "none" is trained by E1
VARIANTS = {"filter": ("filter", None), "sa_off": ("cas", "abl_sa_off.yaml"),
            "nbr_off": ("cas", "abl_nbr_off.yaml"), "dr_off": ("cas", "abl_dr_off.yaml"),
            "csw0": ("cas", "abl_csw0.yaml"), "none": ("none", None)}


def ck(out: str) -> str:
    return f"$(ls -d {out}/*/checkpoint.pt | tail -1)"


def overrides(tune: str, overlay: str | None) -> str:
    s = f"--override {E01_EXP}/{tune}.yaml --override {CAS}"
    return s + (f" --override {EXP}/{overlay}" if overlay else "")


def build(tune: str) -> tuple[list, list, dict]:
    train, evals = [], []
    man = {"test_seeds": TEST_SEEDS, "scenario": SCENARIO, "seeds": SEEDS, "etas": ["0.0", "0.6"],
           "full": {str(s): f"E01/{SCENARIO}/seed{s}/evaluation.json" for s in SEEDS}, "variants": {}}
    for v, (aset, overlay) in VARIANTS.items():
        man["variants"][v] = {}
        for s in SEEDS:
            if v == "none":
                out = f"{RUNS_E01}/{SCENARIO}/unconstrained/seed{s}"
            else:
                out = f"{RUNS}/{v}/seed{s}"
                train.append((f"e05a_{v}_s{s}",
                              f"uv run python -m scripts.train --scenario {SCENARIO} --seed {s} "
                              f"--iterations {ITERATIONS} --n-envs {N_ENVS} {overrides(tune, overlay)} "
                              f"--action-set {aset} --out {out}"))
            ev = f"{RUNS}/{v}/seed{s}/evaluation.json"
            evals.append((f"e05a_eval_{v}_s{s}",
                          f"uv run python -m scripts.evaluate_policy --scenario {SCENARIO} "
                          f"{overrides(tune, overlay)} --action-set {aset} --checkpoint {ck(out)} "
                          f"--only HAPLight-RL --seeds {' '.join(map(str, TEST_SEEDS))} --etas 0 0.6 "
                          f"--n-workers {N_ENVS} --out {ev}"))
            man["variants"][v][str(s)] = f"E05A/{v}/seed{s}/evaluation.json"
    return train, evals, man


def main() -> int:
    sel = json.loads((E01 / "selected.json").read_text(encoding="utf-8"))["selected"]
    train, evals, man = build(sel["haplight"])
    for name, rows in (("jobs_train.tsv", train), ("jobs_eval.tsv", evals)):
        (HERE / name).write_text("".join(f"{n}\t{c}\n" for n, c in rows), encoding="utf-8", newline="\n")
        print(f"{name}: {len(rows)} jobs")
    (HERE / "manifest.json").write_text(json.dumps(man, indent=2) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
