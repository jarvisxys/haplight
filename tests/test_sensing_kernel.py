"""Opt-in empirical sensing kernel (E3 real-calibrated condition) and synthetic-path parity."""
import copy
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.sensing import SensingModel, build_confusion_kernel

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "configs" / "default.yaml").read_text(encoding="utf-8"))
ORDER = CFG["sensing"]["size_order"]
N = len(ORDER)


def old_corrupt_counts(cfg, eta, rng, counts):
    """The pre-change implementation, copied verbatim in behaviour."""
    s = cfg["sensing"]
    mix = s["theta_max"] * eta
    C = (1 - mix) * np.eye(N) + mix * build_confusion_kernel(ORDER)
    n = np.array([counts.get(v, 0.0) for v in ORDER], float)
    q = s["q_max"] * eta
    if q > 0:
        n = np.array([rng.binomial(int(round(k)), 1.0 - q) if k > 0 else 0.0 for k in n], float)
    out = np.zeros_like(n)
    for i, k in enumerate(n):
        k = int(round(k))
        if k > 0:
            out += rng.multinomial(k, C[i]).astype(float)
    return {v: float(out[i]) for i, v in enumerate(ORDER)}


def emp_cfg(K, q):
    cfg = copy.deepcopy(CFG)
    cfg["sensing"]["kernel"] = "empirical"
    cfg["sensing"]["empirical"] = {"K": np.asarray(K).tolist(), "q": list(q)}
    return cfg


def test_default_is_synthetic_and_stream_unchanged():
    assert CFG["sensing"].get("kernel", "synthetic") == "synthetic"
    counts = {v: float(3 + i) for i, v in enumerate(ORDER)}
    for eta in (0.2, 0.6, 1.0):
        sm = SensingModel(CFG, ["m"], eta=eta, rng=np.random.default_rng(5))
        ref_rng = np.random.default_rng(5)
        ref_rng.uniform(0, 1)  # reset_episode draws one bias per movement
        for _ in range(20):
            assert sm.corrupt_counts("m", counts) == old_corrupt_counts(CFG, eta, ref_rng, counts)
        assert sm.dropout_prob == pytest.approx(CFG["sensing"]["q_max"] * eta)


def test_empirical_endpoints():
    rng = np.random.default_rng(0)
    K = rng.dirichlet(np.ones(N) * 0.3, size=N) * 0.3 + np.eye(N) * 0.7
    q = np.linspace(0.05, 0.25, N)
    sm0 = SensingModel(emp_cfg(K, q), ["m"], eta=0.0)
    assert np.allclose(sm0._C, np.eye(N)) and np.allclose(sm0.dropout_probs, 0)
    sm1 = SensingModel(emp_cfg(K, q), ["m"], eta=1.0)
    assert np.allclose(sm1._C, K) and np.allclose(sm1.dropout_probs, q)
    smh = SensingModel(emp_cfg(K, q), ["m"], eta=0.5)
    assert np.allclose(smh._C, 0.5 * np.eye(N) + 0.5 * K)
    assert "kernel=empirical" in repr(smh)


def test_empirical_per_class_dropout_rates():
    q = np.array([0.0, 0.1, 0.2, 0.3, 0.5])
    sm = SensingModel(emp_cfg(np.eye(N), q), ["m"], eta=1.0, rng=np.random.default_rng(1))
    total = np.zeros(N)
    reps = 4000
    for _ in range(reps):
        out = sm.corrupt_counts("m", {v: 10.0 for v in ORDER})
        total += [out[v] for v in ORDER]
    assert np.allclose(total / (10 * reps), 1 - q, atol=0.01)


@pytest.mark.parametrize("K,q", [
    (np.ones((N, N)), np.zeros(N)),               # not row-stochastic
    (np.eye(N - 1), np.zeros(N - 1)),              # wrong shape
    (np.eye(N), np.full(N, 1.0)),                  # q must be < 1
])
def test_empirical_validation(K, q):
    with pytest.raises(ValueError):
        SensingModel(emp_cfg(K, q), ["m"], eta=0.5)


def test_unknown_kernel_rejected():
    cfg = copy.deepcopy(CFG)
    cfg["sensing"]["kernel"] = "measured"
    with pytest.raises(ValueError):
        SensingModel(cfg, ["m"], eta=0.5)


def test_named_empirical_kernel():
    """A second measured detector lives in its own `empirical_<name>` block (decision 0019)."""
    K = np.eye(N) * 0.9 + 0.1 / N
    q = np.linspace(0.2, 0.4, N)
    cfg = emp_cfg(np.eye(N), np.zeros(N))
    cfg["sensing"]["empirical_test"] = {"K": K.tolist(), "q": list(q)}
    cfg["sensing"]["kernel"] = "empirical_test"
    sm = SensingModel(cfg, ["m"], eta=1.0)
    assert np.allclose(sm._C, K) and np.allclose(sm.dropout_probs, q)
    cfg["sensing"]["kernel"] = "empirical_missing"
    with pytest.raises(ValueError):
        SensingModel(cfg, ["m"], eta=0.5)
