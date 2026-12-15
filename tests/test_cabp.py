"""CABP baseline (Gregoire et al. 2015, arXiv:1309.6484v3) and the opt-in
in-edge count channel it reads.

1. The road pressure is Eq. (5) of the paper.
2. Turning the in-edge channel on leaves every existing channel bit-identical
   (it draws from its own, fourth seed stream).
3. At eta = 0 the channel equals the halting vehicles on each incoming edge,
   each vehicle once, from raw traci queries.
4. CABP runs and its choices follow Algorithm 1.
"""
from __future__ import annotations

import copy
import multiprocessing as mp
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.controllers import CABP, MaxPressure, cabp_pressure
from src.env import HAPLightEnv
from src.hap import Fleet

ROOT = Path(__file__).resolve().parents[1]
CFG_PATH = ROOT / "configs" / "default.yaml"
NET_DIRS = {"s1": ROOT / "nets" / "arterial5", "s2": ROOT / "nets" / "grid4x4"}


def _short_cfg(episode_length_s: float = 600.0) -> dict:
    cfg = copy.deepcopy(yaml.safe_load(CFG_PATH.read_text()))
    cfg["demand"]["episode_length_s"] = episode_length_s
    return cfg


# -- 1. Eq. (5) ---------------------------------------------------------------

def _eq5(q, c, m, c_inf):
    return min(1.0, (q / c_inf + (2 - c / c_inf) * (q / c) ** m) / (1 + (q / c) ** (m - 1)))


def test_cabp_pressure_is_eq5():
    cfg = _short_cfg()["baselines"]["cabp"]
    m, c_inf = cfg["m"], cfg["c_inf"]
    assert (m, c_inf) == (2, 200.0), "paper Sec. V-A values"
    for c in (13.3, 26.7, 53.3):
        assert cabp_pressure(0.0, c, m, c_inf) == 0.0
        assert cabp_pressure(c, c, m, c_inf) == pytest.approx(1.0)
        assert cabp_pressure(2 * c, c, m, c_inf) == 1.0
        prev = -1.0
        for k in range(41):
            q = c * k / 40
            v = cabp_pressure(q, c, m, c_inf)
            assert v == pytest.approx(_eq5(q, c, m, c_inf), abs=1e-12)
            assert v >= prev - 1e-12, "P must be non-decreasing in Q"
            prev = v
    # m = 2: P = (Q/Cinf + (2 - C/Cinf)(Q/C)^2) / (1 + Q/C); a hand value.
    assert cabp_pressure(10.0, 20.0, 2, 200.0) == pytest.approx(
        (0.05 + 1.9 * 0.25) / 1.5, abs=1e-12)


# -- 2. other channels unchanged ------------------------------------------------

def _trajectory(scenario: str, in_edge_counts: bool, out_queue) -> None:
    import pyarrow  # noqa: F401  (pyarrow before libsumo, see CLAUDE.md)
    cfg = _short_cfg()
    env = HAPLightEnv(str(NET_DIRS[scenario]), cfg, Fleet.from_config(cfg), seed=11,
                      eta=0.6, estimator="count", in_edge_counts=in_edge_counts)
    ctl = MaxPressure(env)
    keys = ("counts_hat", "counts_hat_downstream", "x_hat", "w_hat", "running_counts_hat")
    rows = []
    try:
        env.reset()
        info = env.info
        for _ in range(40):
            a = ctl.act(None, info)
            _, r, done, info = env.step(a)
            rows.append((repr({k: info[k] for k in keys}), repr(r), repr(a)))
            if done:
                break
        n_in = 0 if info["in_edge_counts_hat"] is None else len(info["in_edge_counts_hat"])
    finally:
        env.close()
    out_queue.put((rows, n_in))


def _run_spawned(target, *args):
    ctx = mp.get_context("spawn")
    q = ctx.Queue()
    p = ctx.Process(target=target, args=(*args, q))
    p.start()
    out = q.get(timeout=600)
    p.join()
    return out


@pytest.mark.parametrize("scenario", ["s1", "s2"])
def test_in_edge_channel_leaves_other_channels_identical(scenario):
    if not NET_DIRS[scenario].exists():
        pytest.skip("run scripts/build_nets.py first")
    off, n_off = _run_spawned(_trajectory, scenario, False)
    on, n_on = _run_spawned(_trajectory, scenario, True)
    assert n_off == 0 and n_on > 0
    assert len(off) == len(on) >= 30
    assert off == on, "in_edge_counts=True changed an existing channel"


# -- 3. unique in-edge count -------------------------------------------------

def _independent_edge_queue(env, edge: str) -> float:
    traci = env._traci
    n = 0.0
    for k in range(env._n_lanes_edge[edge]):
        lane = f"{edge}_{k}"
        lane_len = env._lane_length[lane]
        for vid in traci.lane.getLastStepVehicleIDs(lane):
            if traci.vehicle.getSpeed(vid) >= env.stop_speed:
                continue
            dist = lane_len - traci.vehicle.getLanePosition(vid)
            if 0.0 <= dist <= env.catchment_len:
                n += 1
    return n


@pytest.mark.parametrize("scenario", ["s1", "s2"])
def test_in_edge_counts_are_unique_vehicles(scenario):
    if not NET_DIRS[scenario].exists():
        pytest.skip("run scripts/build_nets.py first")
    cfg = _short_cfg()
    env = HAPLightEnv(str(NET_DIRS[scenario]), cfg, Fleet.from_config(cfg), seed=0,
                      eta=0.0, estimator="count", in_edge_counts=True)
    ctl = CABP(env)
    nonzero = 0
    try:
        env.reset()
        info = env.info
        for _ in range(40):
            _, _, done, info = env.step(ctl.act(None, info))
            for i in env.intersections:
                for e, counts in info["in_edge_counts_hat"][i].items():
                    exp = _independent_edge_queue(env, e)
                    assert sum(counts.values()) == pytest.approx(exp, abs=1e-6), (i, e)
                    nonzero += exp > 0
            if done:
                break
    finally:
        env.close()
    assert nonzero >= 10, "vacuous: too few non-empty edges sampled"


# -- 4. Algorithm 1 -------------------------------------------------------------

def test_cabp_choice_follows_algorithm_1():
    if not NET_DIRS["s2"].exists():
        pytest.skip("run scripts/build_nets.py first")
    cfg = _short_cfg()
    env = HAPLightEnv(str(NET_DIRS["s2"]), cfg, Fleet.from_config(cfg), seed=3,
                      eta=0.0, estimator="count", in_edge_counts=True)
    ctl = CABP(env)
    m, c_inf = ctl.m, ctl.c_inf
    checked = 0
    try:
        env.reset()
        info = env.info
        for _ in range(60):
            act = ctl.act(None, info)
            for i in env.intersections:
                mask = info["action_masks"][i]
                assert mask[act[i]]
                w = {}
                for mv in env.movements[i]:
                    a, b = mv.split("->")
                    qa = sum(info["in_edge_counts_hat"][i][a].values())
                    qb = sum(info["counts_hat_downstream"][i][mv].values())
                    pa = _eq5(qa, ctl.capacity(a), m, c_inf)
                    pb = _eq5(qb, ctl.capacity(b), m, c_inf)
                    w[mv] = max(pa - pb, 0.0)
                vals = {p: sum(env.mu[i][mv] * w[mv] for mv in env.phases[i][p])
                        for p in range(len(env.phases[i])) if mask[p]}
                assert vals[act[i]] == pytest.approx(max(vals.values()), abs=1e-9)
                checked += max(vals.values()) > 0
            _, _, done, info = env.step(act)
            if done:
                break
    finally:
        env.close()
    assert checked >= 50, "vacuous: CABP never saw a positive pressure"
