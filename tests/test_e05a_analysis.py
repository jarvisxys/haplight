"""E5 ablation job list and analysis on synthetic outputs (no SUMO)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


A = _load("e05a_analysis", "experiments/E05_ablations/analysis.py")
J = _load("e05a_jobs", "experiments/E05_ablations/make_jobs.py")
N = 15
CFG = {"evaluation": {"bootstrap_resamples": 300, "alpha": 0.05}}


def _ep(rng, att, tp=1000.0, deadlock=None):
    return {"att": (att * (1 + 0.01 * rng.standard_normal(N))).tolist(),
            "aql": (att / 10 * (1 + 0.01 * rng.standard_normal(N))).tolist(),
            "tp": [tp] * N, "deadlock": deadlock or [0.0] * N}


def _files(rng, att, with_mp=False, deadlock=None):
    out = {}
    for s in ("0", "1", "2"):
        raw = {}
        for eta in ("0.0", "0.6"):
            raw[eta] = {"HAPLight-RL": _ep(rng, att, deadlock=deadlock)}
            if with_mp:
                raw[eta]["MaxPressure"] = _ep(rng, 330)
        out[s] = {"raw": raw}
    return out


def test_ablation_effects_and_failures():
    rng = np.random.default_rng(0)
    full = _files(rng, 300, with_mp=True)
    variants = {"worse": _files(rng, 330), "same": _files(rng, 300),
                "deadlocks": _files(rng, 300, deadlock=[1.0] + [0.0] * (N - 1))}
    df = A.analyse(full, variants, ["0.0", "0.6"], CFG, np.random.default_rng(1))
    w = df[(df.variant == "worse") & (df.metric == "att") & (df.eta == 0.6)].iloc[0]
    assert w.significant and np.isclose(w.median_rel, 0.10, atol=0.01) and w.ci_lo > 0
    s = df[(df.variant == "same") & (df.metric == "att") & (df.eta == 0.6)].iloc[0]
    assert s.ci_lo < 0 < s.ci_hi
    dl = df[(df.variant == "deadlocks") & (df.metric == "att") & (df.eta == 0.0)].iloc[0]
    assert dl.variant_failed == 3 and dl.full_failed == 0 and dl.n == 3 * N
    assert len(df) == 2 * 2 * 3


def test_job_lists():
    train, evals, man = J.build("tune_lr3e-4_ent0.01")
    assert len(train) == 5 * 3 and len(evals) == 6 * 3       # "none" is trained by E1
    t = dict(train)
    assert "--action-set filter" in t["e05a_filter_s0"]
    assert t["e05a_dr_off_s2"].endswith("--action-set cas --out /scratch/user6/haplight/runs/E05A/dr_off/seed2")
    assert "abl_dr_off.yaml" in t["e05a_dr_off_s2"] and "tune_lr3e-4_ent0.01.yaml" in t["e05a_dr_off_s2"]
    e = dict(evals)
    assert "E01/s2/unconstrained/seed1" in e["e05a_eval_none_s1"] and "--action-set none" in e["e05a_eval_none_s1"]
    assert "abl_nbr_off.yaml" in e["e05a_eval_nbr_off_s0"] and "--only HAPLight-RL" in e["e05a_eval_nbr_off_s0"]
    assert man["full"]["2"] == "E01/s2/seed2/evaluation.json"
