"""
Certified Action Set tests (v3 plan C3, Sec. "Immediate next steps" item 6):
argmax in CAS; CAS(0,0) equals greedy up to tie-breaking; mask never empty;
plus nesting in (gamma, C) and agreement with GreedyHAP on a real episode.

Run:  pytest tests/test_cas.py -v
"""
import copy
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.cas import CertifiedActionSet, certified_mask, certified_set_size

ROOT = Path(__file__).resolve().parents[1]
NET_DIR = ROOT / "nets" / "arterial5"
CFG_PATH = ROOT / "configs" / "default.yaml"

GRID = [(0.0, 0.0), (0.1, 0.0), (0.3, 0.0), (0.0, 5.0), (0.2, 5.0), (0.5, 50.0), (0.9, 500.0)]


# -- pure function ------------------------------------------------------------

def test_hand_worked_example():
    p = [10.0, 8.0, 9.5, -3.0]
    allowed = [True, True, True, True]
    # threshold = 10 - 0.1*10 - 0 = 9
    assert certified_mask(p, allowed, 0.1, 0.0).tolist() == [True, False, True, False]
    # threshold = 10 - 0.1*10 - 1.5 = 7.5
    assert certified_mask(p, allowed, 0.1, 1.5).tolist() == [True, True, True, False]
    # gamma=C=0: only the argmax
    assert certified_mask(p, allowed, 0.0, 0.0).tolist() == [True, False, False, False]


def test_positive_part_when_max_pressure_is_negative():
    """gamma only scales [P*]^+, so with P* <= 0 the set is governed by C alone."""
    p = [-2.0, -2.5, -10.0]
    allowed = [True, True, True]
    assert certified_mask(p, allowed, 0.9, 0.0).tolist() == [True, False, False]
    assert certified_mask(p, allowed, 0.9, 0.5).tolist() == [True, True, False]


def test_max_taken_over_allowed_phases_only():
    """A disallowed phase with the highest pressure neither enters the set
    nor raises the bar for the allowed ones (P* is over M_i)."""
    p = [100.0, 5.0, 4.0]
    allowed = [False, True, True]
    assert certified_mask(p, allowed, 0.0, 0.0).tolist() == [False, True, False]
    assert certified_mask(p, allowed, 0.3, 0.0).tolist() == [False, True, True]


def test_ties_all_kept_at_zero_slack():
    assert certified_mask([3.0, 3.0, 1.0], [True] * 3, 0.0, 0.0).tolist() == [True, True, False]


@pytest.mark.parametrize("bad", [(-0.1, 0.0), (1.0, 0.0), (0.5, -1.0)])
def test_rejects_invalid_slack(bad):
    with pytest.raises(ValueError):
        certified_mask([1.0], [True], *bad)


def test_rejects_empty_allowed_set_and_bad_shapes():
    with pytest.raises(ValueError):
        certified_mask([1.0, 2.0], [False, False], 0.1, 0.0)
    with pytest.raises(ValueError):
        certified_mask([1.0, 2.0], [True], 0.1, 0.0)


def test_random_properties():
    """For random pressures and masks: non-empty, subset of the allowed set,
    contains the argmax, equals the argmax set at zero slack, and is nested
    (monotone non-decreasing) in gamma and in C."""
    rng = np.random.default_rng(0)
    for _ in range(2000):
        n = int(rng.integers(1, 9))
        p = rng.normal(0.0, 50.0, n) * rng.choice([1e-3, 1.0, 1e3])
        allowed = rng.random(n) < 0.7
        allowed[rng.integers(n)] = True
        p_star = p[allowed].max()
        argmax = allowed & (p == p_star)
        prev = None
        for gamma, C in GRID:
            m = certified_mask(p, allowed, gamma, C)
            assert m.any()
            assert not (m & ~allowed).any()
            assert (m | ~argmax).all(), "argmax missing from CAS"
            if gamma == 0.0 and C == 0.0:
                assert (m == argmax).all()
            if prev is not None and gamma >= prev[0] and C >= prev[1]:
                assert (m | ~prev[2]).all(), "CAS not nested in (gamma, C)"
            prev = (gamma, C, m)


# -- on a real episode --------------------------------------------------------

@pytest.mark.skipif(not NET_DIR.exists(), reason="run scripts/build_nets.py first")
@pytest.mark.parametrize("storage_aware,storage_ref", [(False, "edge"), (True, "edge"), (True, "visible")])
def test_cas_on_episode_contains_greedy(storage_aware, storage_ref):
    """S1, eta=0.6, 600 s, actions drawn uniformly from CAS(0.3, 0) so the
    states are not only those greedy control visits. At every decision and
    intersection: the GreedyHAP action (same storage-awareness) is in every
    CAS on the grid; CAS(0,0) is the set of greedy-equivalent phases; every
    mask is a non-empty subset of the env mask; sets are nested."""
    from src.controllers import GreedyHAP
    from src.env import HAPLightEnv
    from src.hap import Fleet

    cfg = copy.deepcopy(yaml.safe_load(CFG_PATH.read_text()))
    cfg["demand"]["episode_length_s"] = 600.0
    cfg["hap"]["storage_reference"] = storage_ref
    fleet = Fleet.from_config(cfg)
    env = HAPLightEnv(str(NET_DIR), cfg, fleet, seed=3, eta=0.6, estimator="area")
    rng = np.random.default_rng(3)
    try:
        obs = env.reset()
        info = env.info
        for i in env.intersections:
            for mv, cap in env.storage[i].items():
                assert 0 < env.storage_visible[i][mv] <= cap
        greedy = GreedyHAP(env, storage_aware=storage_aware)
        cas = {g: CertifiedActionSet(env, *g, storage_aware=storage_aware) for g in GRID}
        driver = CertifiedActionSet(env, 0.3, 0.0, storage_aware=storage_aware)
        n_checks = n_larger = 0
        truncated = False
        while not truncated:
            g_act = greedy.act(obs, info)
            masks = {g: c.masks(info) for g, c in cas.items()}
            for i in env.intersections:
                env_mask = info["action_masks"][i]
                for g in GRID:
                    m = masks[g][i]
                    assert m.any()
                    assert not (m & ~env_mask).any()
                    assert m[g_act[i]], f"greedy action not in CAS{g} at {i}"
                # nested wherever (gamma, C) are ordered in both coordinates;
                # GRID is not a chain ((0.3, 0) vs (0, 5) depends on P*)
                for g1 in GRID:
                    for g2 in GRID:
                        if g1[0] <= g2[0] and g1[1] <= g2[1]:
                            assert (masks[g2][i] | ~masks[g1][i]).all(), (g1, g2, i)
                n_checks += 1
                n_larger += int(masks[(0.3, 0.0)][i].sum() > 1)
            drive = driver.masks(info)
            actions = {i: int(rng.choice(np.flatnonzero(drive[i]))) for i in env.intersections}
            obs, _, truncated, info = env.step(actions)
    finally:
        env.close()
    assert n_checks > 0
    # The test is only informative if the CAS sometimes offers a real choice.
    assert n_larger > 0, "CAS(0.3, 0) never contained more than one phase"


def test_from_config_reads_rl_cas_block():
    cfg = yaml.safe_load(CFG_PATH.read_text())

    class _Env:
        intersections = ()

    env = _Env()
    env.cfg = cfg
    c = CertifiedActionSet.from_config(env, cfg)
    assert c.gamma == cfg["rl"]["cas"]["gamma"]
    assert c.C == cfg["rl"]["cas"]["C"]
    assert c.storage_aware == cfg["rl"]["cas"]["storage_aware"]


@pytest.mark.skipif(not NET_DIR.exists(), reason="run scripts/build_nets.py first")
def test_training_worker_with_cas():
    """scripts.train.run_episode_worker(action_set="cas"): no step is filtered,
    every sampled action lies in the stored mask (the one PPO re-evaluates), and
    at gamma=C=0 the stored mask is the greedy (argmax) set, a single phase
    except on ties (about 10 % of decisions here, mostly equal zero pressures
    while queues are still empty). The two gamma values drive different
    trajectories, so their set sizes are not compared here."""
    import torch

    from scripts.train import run_episode_worker
    from src.policy import HAPLightPolicy

    cfg = copy.deepcopy(yaml.safe_load(CFG_PATH.read_text()))
    cfg["demand"]["episode_length_s"] = 300.0
    state = {k: v.clone() for k, v in HAPLightPolicy(cfg).state_dict().items()}
    out = {}
    for gamma in (0.0, 0.5):
        cfg["rl"]["cas"]["gamma"] = gamma
        cfg["rl"]["cas"]["C"] = 0.0
        torch.manual_seed(0)
        r = run_episode_worker(state, cfg, str(NET_DIR), float("nan"), 0, 0, 0, 0.3, False, "cas")
        steps = [s for t in r["trajectories"].values() for s in t.steps]
        assert steps and r["n_total"] == len(steps)
        assert r["n_filter_active"] == 0 and not any(s.filtered for s in steps)
        assert all(s.mask[s.action] for s in steps)
        out[gamma] = r["n_cas_singleton"] / r["n_total"]
    assert out[0.0] > 0.8


def test_diagnostic_set_size_matches_certified_mask():
    """certified_set_size (sorted pressures, used by scripts/cas_set_size.py)
    == |certified_mask|."""
    rng = np.random.default_rng(1)
    for _ in range(500):
        p = rng.normal(0.0, 30.0, int(rng.integers(1, 7)))
        p_desc = np.sort(p)[::-1]
        for gamma, C in GRID:
            assert certified_set_size(p_desc, gamma, C) == int(certified_mask(p, [True] * len(p), gamma, C).sum())


# -- storage reference (E0 rule R5) ---------------------------------------------

def _storage_env(ref: str):
    from types import SimpleNamespace

    env = SimpleNamespace(
        cfg={"hap": {"storage_reference": ref}},
        movements={"a": ["e1->e2", "e3->e2"]},
        mu={"a": {"e1->e2": 1.0, "e3->e2": 1.0}},
        storage={"b": {"e2->e9": 100.0}},
        storage_visible={"b": {"e2->e9": 50.0}},
        downstream_by_edge={"e2": [("b", "e2->e9")]},
    )
    info = {"x_hat": {"a": {"e1->e2": 10.0, "e3->e2": 4.0}, "b": {"e2->e9": 45.0}},
            "w_hat": {"a": {"e1->e2": 10.0, "e3->e2": 4.0}}}
    return env, info


def test_storage_reference_edge_vs_visible():
    """Downstream sensed occupancy 45: 0.45 of the edge (barrier idle at
    theta 0.15) but 0.90 of the visible storage (barrier engaged)."""
    from src.controllers import hap_pressure_inputs

    env, info = _storage_env("edge")
    _, mu_edge = hap_pressure_inputs(env, info, "a", storage_aware=True, theta=0.15)
    assert mu_edge == env.mu["a"]
    env, info = _storage_env("visible")
    _, mu_vis = hap_pressure_inputs(env, info, "a", storage_aware=True, theta=0.15)
    assert all(abs(v - (1 - 0.90) / 0.15) < 1e-9 for v in mu_vis.values())
    _, mu_plain = hap_pressure_inputs(env, info, "a", storage_aware=False, theta=0.15)
    assert mu_plain == env.mu["a"]


def test_storage_reference_rejects_unknown_value():
    from src.controllers import hap_pressure_inputs

    env, info = _storage_env("lanes")
    with pytest.raises(ValueError, match="storage_reference"):
        hap_pressure_inputs(env, info, "a", storage_aware=True, theta=0.15)
