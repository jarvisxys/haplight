"""E3 analysis and job list on synthetic evaluate_policy outputs (no SUMO)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


A = _load("e03_analysis", "experiments/E03_robustness/analysis.py")
J = _load("e03_jobs", "experiments/E03_robustness/make_jobs.py")

ETAS = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
N_TEST = 8


def _episode_metrics(base: float, slope: float, etas, rng, deadlock_at=None):
    out = {}
    for e in etas:
        att = base * (1 + slope * e) * (1 + 0.01 * rng.standard_normal(N_TEST))
        out[A._key(e)] = {"att": att.tolist(), "att_ins": (att + 5).tolist(),
                          "deadlock": [1.0 if deadlock_at == e and k == 0 else 0.0 for k in range(N_TEST)],
                          "unserved_demand": [0.0] * N_TEST, "unserved_end": [0.0] * N_TEST,
                          "tp": [1000.0] * N_TEST}
    return out


def _fake_root(tmp: Path, rl_slope: float, classical_slope: float) -> tuple[Path, dict]:
    rng = np.random.default_rng(1)
    man = {"test_seeds": list(range(N_TEST)), "eta_grid": ETAS, "classical": A.PRIMARY + ["GreedyHAP-SA"],
           "train_seeds": [0, 1, 2], "learned_seeds": [0], "scenarios": {"s2": {
               "learned": ["MPLight"], "fixedtime": None, "kernels": {}}}}
    for kernel in ("synthetic", "rtdetr"):
        etas = ETAS if kernel == "synthetic" else ETAS[1:]
        km = man["scenarios"]["s2"]["kernels"][kernel] = {"etas": etas, "classical": f"{kernel}/c.json", "policy": {}}
        raw = {}
        for name in man["classical"]:
            for k, v in _episode_metrics(300.0, classical_slope, etas, rng,
                                         deadlock_at=1.0 if name == "CABP" else None).items():
                raw.setdefault(k, {})[name] = v
        (tmp / kernel).mkdir(parents=True, exist_ok=True)
        (tmp / km["classical"]).write_text(json.dumps({"raw": raw}))
        for ts in man["train_seeds"]:
            raw = {}
            for k, v in _episode_metrics(280.0, rl_slope, etas, rng).items():
                raw.setdefault(k, {})[A.RL] = v
            if ts == 0:
                for k, v in _episode_metrics(320.0, classical_slope, etas, rng).items():
                    raw[k]["MPLight"] = v
            km["policy"][str(ts)] = f"{kernel}/seed{ts}.json"
            (tmp / km["policy"][str(ts)]).write_text(json.dumps({"raw": raw}))
    return tmp, man


CFG = {"evaluation": {"bootstrap_resamples": 400, "alpha": 0.05}}


def test_slopes_recover_linear_trend():
    etas = ETAS
    r = np.stack([np.stack([1 + 0.3 * np.asarray(etas)] * 4, axis=1)] * 2)  # (2, 6, 4)
    s = A.slopes(r, etas)
    assert s.shape == (2, 4)
    assert np.allclose(s, 0.3)
    assert np.allclose(A.slopes(r, etas, [0.6, 0.8, 1.0]), 0.3)


def test_h3_holds_when_rl_degrades_slower(tmp_path):
    root, man = _fake_root(tmp_path, rl_slope=0.05, classical_slope=0.40)
    res = A.analyse(root, man, CFG, "att")
    t = res["tests"]
    fam = t[(t.in_family) & (t.kernel == "synthetic")]
    assert set(fam.comparator) == set(A.PRIMARY)
    assert fam.h3_holds.all()
    assert (fam.delta < 0).all()
    # GreedyHAP-SA and the learned baseline are reported, outside the family
    rep = t[~t.in_family]
    assert {"GreedyHAP-SA", "MPLight"} <= set(rep.comparator)
    assert rep.get("p_holm") is None or rep.p_holm.isna().all()
    # measured kernel takes eta 0 from the synthetic files: relative level at 0 is exactly 1
    lv = res["levels"]
    assert np.allclose(lv[(lv.kernel == "rtdetr") & (lv.eta == 0.0)].median_relative, 1.0)
    # deadlock counted with a Wilson interval
    f = res["failures"]
    row = f[(f.method == "CABP") & (f.eta == 1.0) & (f.outcome == "deadlock") & (f.kernel == "synthetic")].iloc[0]
    assert row.k == 1 and row.n == N_TEST and 0 < row.ci_lo < row.ci_hi


def test_h3_fails_when_rl_degrades_faster(tmp_path):
    root, man = _fake_root(tmp_path, rl_slope=0.45, classical_slope=0.30)
    res = A.analyse(root, man, CFG, "att_ins")
    fam = res["tests"][res["tests"].in_family]
    assert not fam.h3_holds.any()
    assert (fam.delta > 0).all() and (fam.p_one_sided > 0.5).all()


def test_job_list_shape():
    cfg = {"sensing": {"eval_eta_grid": ETAS},
           "evaluation": {"robustness_episodes_per_seed": 20, "seeds": [0, 1, 2, 3, 4]}}
    e01 = {"scenarios": {sc: {"train_logs": {"HAPLight-RL": [], "MPLight": [], "Com-MP": []}}
                         for sc in ("s2", "s3")}}
    jobs, man = J.build(cfg, e01, learned_seeds=3)
    # per scenario: fixedtime + 3 kernels x (classical + 5 training seeds)
    assert len(jobs) == 2 * (1 + 3 * 6)
    cmds = dict(jobs)
    syn = cmds["e03_s2_synthetic_classical"]
    assert "--etas 0 0.2 0.4 0.6 0.8 1" in syn and "--add-controller CABP" in syn
    assert "--seeds 3000" in syn and "3019 --etas" in syn
    rt = cmds["e03_s2_rtdetr_s0"]
    assert "kernel_rtdetr.yaml" in rt and "--etas 0.2 0.4" in rt
    assert "--only HAPLight-RL MPLight Com-MP" in rt and "baseline-checkpoint com_mp=" in rt
    assert "--only HAPLight-RL --seeds" in cmds["e03_s2_rtdetr_s4"]  # learned only on seeds 0-2
    assert "--only FixedTime" in cmds["e03_s3_fixedtime"] and "--etas 0 " in cmds["e03_s3_fixedtime"]
    assert man["scenarios"]["s3"]["learned"] == ["MPLight", "Com-MP"]


def test_stranded_rule_against_eta0():
    # (n_train=1, n_eta=3, n_test=4): eta index 1 and 2 against index 0
    ue = np.array([[[0, 2, 0, 0], [3, 2, 0, 0], [0, 2, 0, 0]]], float)
    tp = np.array([[[1000, 1000, 1000, 1000], [1000, 1000, 960, 1000], [1000, 1000, 940, 1000]]], float)
    c = {"unserved_end": ue, "tp": tp}
    assert not A.stranded(c, 0).any()
    # seed 0: queue appears where eta 0 had none; seed 1: queue already at eta 0 -> not stranded
    assert A.stranded(c, 1).tolist() == [[True, False, False, False]]
    # seed 2: TP 940 < 0.95 * 1000
    assert A.stranded(c, 2).tolist() == [[False, False, True, False]]
