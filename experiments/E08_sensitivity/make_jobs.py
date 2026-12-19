"""
E8 job lists (prereg_DRAFT.md). Run after E1's main training and `select` stage.

    uv run python experiments/E08_sensitivity/make_jobs.py            # jobs_*.tsv, manifest.json
    uv run python experiments/E08_sensitivity/make_jobs.py build OUT  # perturbed nets (server job)

`build` writes one folder per composition condition under OUT. Each holds the scenario's net
built by build_nets.py with the condition's overlay, plus the nominal folder's estimator
calibration (a_bar_per_movement.json) and FixedTime design (movement_demand.json), so that
only the traffic changes. It checks that every *.net.xml equals the nominal one apart from its
header, and writes the realised class mix of each route file to OUT/build.json.

Jobs: jobs_train.tsv (HAPLight-RL at dt = 10 s, S2/S3, seeds 0-2, E1's selected setting),
jobs_eval.tsv (one evaluate_policy run per scenario, condition and training seed, test seeds
6000-6029, eta 0.6; the training-seed-0 run of each condition also runs the classical
controllers). run_all.sh runs build, then train, then eval. Paths are the server's.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
EXP = "experiments/E08_sensitivity"
CAS = "experiments/E05_cas_grid/cas_c6.yaml"       # decision 0020, as E1
E1_EXP = "experiments/E01_main_comparison"
RUNS_E01 = "/scratch/user6/haplight/runs/E01"
RUNS = "/scratch/user6/haplight/runs/E08"
SCENARIOS = {"s2": "grid4x4", "s3": "omr4"}
TRAIN_SEEDS = list(range(5))                        # E1's
DT_SEEDS = [0, 1, 2]
TEST_SEEDS = list(range(6000, 6030))
ETA = "0.6"
ITERATIONS = 42                                     # decision 0020, as E1
N_ENVS = 8
CLASSICAL = ["GreedyHAP", "MaxPressure", "FixedTime"]
CALIBRATION_FILES = ["a_bar_per_movement.json", "movement_demand.json"]

# condition -> (evaluation overlays, composition overlay for build_nets or None, dispersion)
# "{sc}" in an overlay name is replaced by the scenario key.
CONDITIONS = {
    "nominal": ([], None, None),
    "equiv_m20": (["equiv_m20"], None, None),
    "equiv_p20": (["equiv_p20"], None, None),
    "comp_2w42": ([], "comp_2w42", None),
    "comp_2w82": ([], "comp_2w82", None),
    "comp_uniform": ([], "comp_uniform_{sc}", 0.0),
    "comp_uvh26": ([], "comp_uvh26", 0.0),
}
REFERENCE = {c: "nominal" for c in CONDITIONS if c != "nominal"}
REFERENCE["comp_uvh26"] = "comp_uniform"


def ck(out: str) -> str:
    return f"$(ls -d {out}/*/checkpoint.pt | tail -1)"


def eval_cmd(sc: str, ckpt_dir: str, overlays: list, net_dir: str | None, only: list, out: str) -> str:
    ovs = " ".join(f"--override {o}" for o in [CAS] + overlays)
    nd = f" --net-dir {net_dir}" if net_dir else ""
    return (f"uv run python -m scripts.evaluate_policy --scenario {sc}{nd} {ovs} --action-set cas "
            f"--checkpoint {ck(ckpt_dir)} --only {' '.join(only)} "
            f"--seeds {' '.join(map(str, TEST_SEEDS))} --etas {ETA} --n-workers {N_ENVS} --out {out}")


def jobs(selected: dict) -> tuple[list, list, dict]:
    train, evals = [], []
    man = {"test_seeds": TEST_SEEDS, "eta": ETA, "classical": CLASSICAL, "reference": REFERENCE,
           "conditions": {}, "dt10": {}, "build": "E08/nets/build.json"}
    for cond, (ovs, comp, _) in CONDITIONS.items():
        man["conditions"][cond] = {}
        for sc, net in SCENARIOS.items():
            net_dir = f"{RUNS}/nets/{cond}/{net}" if comp else None
            man["conditions"][cond][sc] = {}
            for s in TRAIN_SEEDS:
                only = ["HAPLight-RL"] + (CLASSICAL if s == 0 else [])
                out = f"{RUNS}/{sc}/{cond}/seed{s}/evaluation.json"
                evals.append((f"e08_{sc}_{cond}_s{s}",
                              eval_cmd(sc, f"{RUNS_E01}/{sc}/seed{s}/haplight", [f"{EXP}/{o}.yaml" for o in ovs],
                                       net_dir, only, out)))
                man["conditions"][cond][sc][str(s)] = f"E08/{sc}/{cond}/seed{s}/evaluation.json"
    tune = f"{E1_EXP}/{selected['haplight']}.yaml"
    for sc in SCENARIOS:
        man["dt10"][sc] = {}
        for s in DT_SEEDS:
            tout = f"{RUNS}/{sc}/dt10/train/seed{s}"
            train.append((f"e08_{sc}_dt10_train_s{s}",
                          f"uv run python -m scripts.train --scenario {sc} --seed {s} --iterations {ITERATIONS} "
                          f"--n-envs {N_ENVS} --override {tune} --override {EXP}/dt10.yaml --action-set cas "
                          f"--override {CAS} --out {tout}"))
            only = ["HAPLight-RL"] + (CLASSICAL if s == 0 else [])
            out = f"{RUNS}/{sc}/dt10/seed{s}/evaluation.json"
            evals.append((f"e08_{sc}_dt10_s{s}", eval_cmd(sc, tout, [f"{EXP}/dt10.yaml"], None, only, out)))
            man["dt10"][sc][str(s)] = f"E08/{sc}/dt10/seed{s}/evaluation.json"
    return train, evals, man


def net_body(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    return text[text.index("<net "):]


def build(out: Path) -> int:
    sys.path.insert(0, str(HERE))
    from realised_mix import mix  # noqa: E402

    report = {}
    for cond, (_, comp, disp) in CONDITIONS.items():
        if comp is None:
            continue
        for sc, net in SCENARIOS.items():
            ov = ROOT / EXP / f"{comp.format(sc=sc)}.yaml"
            cmd = [sys.executable, str(ROOT / "scripts/build_nets.py"), "--scenario", sc,
                   "--override", str(ov), "--out", str(out / cond)]
            if disp is not None:
                cmd += ["--composition-dispersion", str(disp)]
            subprocess.run(cmd, check=True, cwd=ROOT, stdout=subprocess.DEVNULL)
            dst, nom = out / cond / net, ROOT / "nets" / net
            for f in CALIBRATION_FILES:
                shutil.copyfile(nom / f, dst / f)
            if net_body(dst / f"{net}.net.xml") != net_body(nom / f"{net}.net.xml"):
                raise SystemExit(f"{cond}/{net}: net.xml differs from nominal beyond the header")
            report.setdefault(cond, {})[sc] = mix(str(dst / f"{net}.rou.xml"))
    for sc, net in SCENARIOS.items():
        report.setdefault("nominal", {})[sc] = mix(str(ROOT / "nets" / net / f"{net}.rou.xml"))
    (out / "build.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    for cond, d in report.items():
        print(cond, d)
    return 0


def write(name: str, rows: list) -> None:
    (HERE / name).write_text("".join(f"{n}\t{c}\n" for n, c in rows), encoding="utf-8", newline="\n")
    print(f"{name}: {len(rows)} jobs")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", nargs="?", default="jobs", choices=["jobs", "build"])
    ap.add_argument("out", nargs="?", type=Path, help="build: output folder for the perturbed nets")
    ap.add_argument("--selected", type=Path, default=ROOT / E1_EXP / "selected.json")
    args = ap.parse_args()
    if args.stage == "build":
        if args.out is None:
            raise SystemExit("build needs OUT")
        return build(args.out)
    if not args.selected.exists():
        raise SystemExit(f"{args.selected} missing: E8's job list follows E1's select stage")
    selected = json.loads(args.selected.read_text(encoding="utf-8"))["selected"]
    train, evals, man = jobs(selected)
    write("jobs_train.tsv", train)
    write("jobs_eval.tsv", evals)
    (HERE / "manifest.json").write_text(json.dumps(man, indent=2) + "\n", encoding="utf-8", newline="\n")
    n = sum(len(TEST_SEEDS) * (1 + (len(CLASSICAL) if "GreedyHAP" in c else 0)) for _, c in evals)
    print(f"{n} evaluation episodes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
