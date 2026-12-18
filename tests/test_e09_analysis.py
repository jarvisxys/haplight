"""E9 analysis and job list on synthetic evaluate_policy / E4 outputs (no SUMO)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


A = _load("e09_analysis", "experiments/E09_generalisation/analysis.py")
J = _load("e09_jobs", "experiments/E09_generalisation/make_jobs.py")

N_TEST = 12
CFG = {"evaluation": {"bootstrap_resamples": 300, "alpha": 0.05}}


def _ep(rng, att, n=N_TEST, deadlock_idx=()):
    a = att * (1 + 0.01 * rng.standard_normal(n))
    return {"att": a.tolist(), "aql": (a * 0.7).tolist(), "tp": [1000.0] * n,
            "deadlock": [1.0 if k in deadlock_idx else 0.0 for k in range(n)],
            "unserved_demand": [0.0] * n}


def _root(tmp: Path, z_att: float, mismatch: bool = False, z_dead=()) -> tuple[Path, dict]:
    jobs, man = J.build()
    man = json.loads(json.dumps(man))
    man["train_seeds"] = [0, 1, 2]
    for src in man["zero_shot"]:
        man["zero_shot"][src] = {k: v for k, v in man["zero_shot"][src].items() if int(k) < 3}
    man["e1_target"] = {k: v for k, v in man["e1_target"].items() if int(k) < 3}
    rng = np.random.default_rng(3)
    classical = {eta: {"GreedyHAP": _ep(rng, 300.0), "MaxPressure": _ep(rng, 310.0)} for eta in man["etas"]}
    for s in man["train_seeds"]:
        raw = {eta: {**classical[eta], "HAPLight-RL": _ep(rng, 270.0)} for eta in man["etas"]}
        p = tmp / man["e1_target"][str(s)]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"raw": raw}))
        for src in man["zero_shot"]:
            raw = {eta: {"HAPLight-RL": _ep(rng, z_att, deadlock_idx=z_dead if s == 0 else ())} for eta in man["etas"]}
            if s == 0:
                for eta in man["etas"]:
                    c = json.loads(json.dumps(classical[eta]))
                    if mismatch:
                        c["GreedyHAP"]["att"][0] += 1.0
                    raw[eta].update(c)
            p = tmp / man["zero_shot"][src][str(s)]
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"raw": raw}))
    rows = []
    for sc in ("s1", "s2", "s3"):
        for cell in ("vc0.95", "vc1.05", "vc1.05+surge"):
            for seed in range(9000, 9030):
                for drv, att in (("GreedyHAP", 400.0), ("HAPLight-RL", 360.0), ("MaxPressure", 410.0)):
                    rows.append({"scenario": sc, "condition": cell, "seed": seed, "driver": drv,
                                 "att": att * (1 + 0.01 * rng.standard_normal()), "tp": 1000.0, "deadlock": 0.0})
    df = pd.DataFrame(rows)
    for sc in ("s1", "s2", "s3"):
        p = tmp / man["e4"][sc]
        p.parent.mkdir(parents=True, exist_ok=True)
        df[df.scenario == sc].to_csv(p, index=False)
    return tmp, man


def test_job_list_shape():
    jobs, man = J.build()
    assert len(jobs) == 10
    assert sum("GreedyHAP MaxPressure" in c for _, c in jobs) == 2       # seed-0 job of each source
    assert all("--scenario s3" in c and "--only HAPLight-RL" in c for _, c in jobs)
    assert "/E01/s1/seed3/haplight" in dict(jobs)["e09_s1_to_s3_s3"]


def test_transfer_supported_and_retained_fraction(tmp_path):
    root, man = _root(tmp_path, z_att=285.0)
    res = A.analyse(root, man, CFG)
    t = res["a_tests"]
    assert len(t) == 4 and t.supported.all() and (t.median_rel > 0).all()
    r = res["a_retained"]
    assert r.defined.all()
    assert np.allclose(r.F, 0.5, atol=0.15)                              # (300-285)/(300-270)
    b = res["b_tests"]
    assert len(b) == 9 and b.retains_sign.all()


def test_transfer_fails_when_zero_shot_is_worse(tmp_path):
    root, man = _root(tmp_path, z_att=320.0)
    t = A.analyse(root, man, CFG)["a_tests"]
    assert not t.supported.any() and (t.p > 0.5).all()


def test_failed_zero_shot_episode_takes_worst_rank(tmp_path):
    root, man = _root(tmp_path, z_att=285.0, z_dead=(0, 1))
    res = A.analyse(root, man, CFG)
    t = res["a_tests"]
    assert (t.n_worst_rank_zero_shot == 2).all()
    arms = res["a_arms"]
    assert (arms[arms.arm == "zero-shot"].deadlock_k == 2).all()


def test_classical_mismatch_stops(tmp_path):
    root, man = _root(tmp_path, z_att=285.0, mismatch=True)
    with pytest.raises(ValueError, match="not the same pipeline"):
        A.analyse(root, man, CFG)
