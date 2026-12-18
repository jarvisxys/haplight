"""E7 fairness analysis on synthetic E1-style evaluation outputs (no SUMO)."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e07_analysis", ROOT / "experiments/E07_fairness/analysis.py")
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)

N = 12
CFG = {"evaluation": {"bootstrap_resamples": 500, "alpha": 0.05, "mpe_att_relative": 0.02}}


def _ep(rng, awt, awt2w, tp=1000.0, deadlock=None):
    jit = lambda: 1 + 0.005 * rng.standard_normal(N)  # noqa: E731
    d = {"awt": (awt * jit()).tolist(), "awt_twowheeler": (awt2w * jit()).tolist(),
         "awt_auto": (awt * jit()).tolist(), "awt_bus": (awt * jit()).tolist(),
         "awt_car": (awt * jit()).tolist(), "awt_truck": (awt * jit()).tolist(),
         "pwd": (awt * jit()).tolist(), "tp": [tp] * N,
         "deadlock": [0.0] * N if deadlock is None else deadlock}
    for g in A.GINI:
        d[g] = (0.3 * jit()).tolist()
    return d


def _evals(rl_2w_factor: float, deadlock_rl=None):
    rng = np.random.default_rng(3)
    evals = {}
    for seed in ("0", "1", "2"):
        raw = {}
        for eta in A.ETAS:
            raw[eta] = {"MaxPressure": _ep(rng, 40, 40), "FixedTime": _ep(rng, 50, 50),
                        "GreedyHAP": _ep(rng, 38, 38), "GreedyHAP-SA": _ep(rng, 38, 38),
                        "HAPLight-RL": _ep(rng, 36, 36 * rl_2w_factor, deadlock=deadlock_rl)}
        evals[seed] = {"raw": raw}
    return {"s1": evals}


def test_penalty_detected_and_absent():
    res = A.analyse(_evals(rl_2w_factor=1.2), CFG, np.random.default_rng(0))["primary"]
    rl = res[(res.method == "HAPLight-RL")]
    assert (rl.verdict == "penalty").all()
    assert np.allclose(rl.median_P, 1.2, atol=0.02)
    gh = res[res.method == "GreedyHAP"]
    assert (gh.verdict == "no penalty").all()  # P = 1, interval below 1.02
    assert np.isclose(gh.ci_level.iloc[0], 1 - 0.05 / 6)
    # classical-vs-classical pairs come from one file only
    assert (gh.n_pairs == N).all() and (rl.n_pairs == 3 * N).all()


def test_failed_pairs_are_excluded():
    dl = [1.0] + [0.0] * (N - 1)
    res = A.analyse(_evals(rl_2w_factor=1.0, deadlock_rl=dl), CFG, np.random.default_rng(0))["primary"]
    rl = res[res.method == "HAPLight-RL"].iloc[0]
    assert rl.n_excluded == 3 and rl.n_pairs == 3 * (N - 1)
