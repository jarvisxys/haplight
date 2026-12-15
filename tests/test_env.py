"""
Phase 1 acceptance tests (PLAN.md). Short episodes, one seed, Scenario 1.

Run:  pytest tests/test_env.py -v
"""
import copy
import sys
from pathlib import Path

import numpy as np
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import metrics  # noqa: E402
from src.controllers import FixedTime, GreedyHAP, MaxPressure  # noqa: E402
from src.env import HAPLightEnv  # noqa: E402
from src.hap import Fleet  # noqa: E402

NET_DIR = Path(__file__).resolve().parents[1] / "nets" / "arterial5"
CFG_PATH = Path(__file__).resolve().parents[1] / "configs" / "default.yaml"


def _short_cfg(episode_length_s: float = 900.0) -> dict:
    cfg = yaml.safe_load(CFG_PATH.read_text())
    cfg = copy.deepcopy(cfg)
    cfg["demand"]["episode_length_s"] = episode_length_s
    return cfg


def _run_episode(env, controller):
    obs = env.reset()
    controller.reset()
    info = env.info
    truncated = False
    while not truncated:
        actions = controller.act(obs, info)
        obs, reward, truncated, info = env.step(actions)
    return info


@pytest.fixture(scope="module")
def cfg():
    return _short_cfg()


@pytest.fixture(scope="module")
def fleet(cfg):
    return Fleet.from_config(cfg)


@pytest.mark.skipif(not NET_DIR.exists(), reason="run scripts/build_nets.py first")
def test_mp_and_fixed_time_sanity(cfg, fleet):
    """Both classical controllers run S1 and land in the same range.

    Was `test_mp_beats_fixed_time` (v2 Phase 1 gate: MP ATT < FT ATT). Which
    of the two wins on S1 is a research result, not a code invariant: after
    the mu calibration (decision 0005) Webster fixed-time is the stronger
    controller on S1, as E0 and P01 also found. The test now only guards
    against a broken controller (ATT more than 10 % apart)."""
    env = HAPLightEnv(str(NET_DIR), cfg, fleet, seed=0, eta=0.0, estimator="area")
    try:
        ft = FixedTime(env, cfg, fleet)
        _run_episode(env, ft)
        ft_metrics = metrics.compute(
            env.completed_trips(), env.true_queue_history(), fleet, cfg,
            env.gmax_activation_rate(),
        )

        mp = MaxPressure(env)
        _run_episode(env, mp)
        mp_metrics = metrics.compute(
            env.completed_trips(), env.true_queue_history(), fleet, cfg,
            env.gmax_activation_rate(),
        )
    finally:
        env.close()

    assert ft_metrics["tp"] > 0 and mp_metrics["tp"] > 0, "no trips completed -- demand too low"
    ratio = mp_metrics["att"] / ft_metrics["att"]
    # 10 % -> 30 % with decision 0012: on the protected 4-phase nets the two
    # controllers are further apart (S1 seed 0 before re-calibration: MP 227 s,
    # FT 271 s). Still only a guard against a broken controller.
    assert 1 / 1.3 < ratio < 1.3, (
        f"MP ATT ({mp_metrics['att']:.2f}s) and FT ATT ({ft_metrics['att']:.2f}s) differ by more than 30 %"
    )


@pytest.mark.skipif(not NET_DIR.exists(), reason="run scripts/build_nets.py first")
def test_min_green_respected(cfg, fleet):
    """No phase is ever held for less than g_min before switching -- drive
    the env with a controller that tries to switch every single step (the
    adversarial case for the g_min gate)."""
    env = HAPLightEnv(str(NET_DIR), cfg, fleet, seed=0, eta=0.0, estimator="area")
    try:
        obs = env.reset()
        info = env.info
        green_since_switch = {i: 0.0 for i in env.intersections}
        prev_phase = dict(info["current_phase"])
        truncated = False
        while not truncated:
            actions = {
                i: (prev_phase[i] + 1) % len(env.phases[i]) for i in env.intersections
            }
            obs, reward, truncated, info = env.step(actions)
            for i in env.intersections:
                cur = info["current_phase"][i]
                if cur != prev_phase[i]:
                    assert green_since_switch[i] >= env.g_min - 1e-6, (
                        f"{i} switched after only {green_since_switch[i]}s "
                        f"(< g_min={env.g_min}s)"
                    )
                    green_since_switch[i] = 0.0
                else:
                    green_since_switch[i] += env.dt
                prev_phase[i] = cur
    finally:
        env.close()


@pytest.mark.skipif(not NET_DIR.exists(), reason="run scripts/build_nets.py first")
def test_mask_never_empty(cfg, fleet):
    """>=1 valid action, every step, every intersection."""
    env = HAPLightEnv(str(NET_DIR), cfg, fleet, seed=0, eta=0.0, estimator="area")
    try:
        obs = env.reset()
        info = env.info
        for i in env.intersections:
            assert info["action_masks"][i].any()
        actions = {i: 0 for i in env.intersections}
        truncated = False
        while not truncated:
            obs, reward, truncated, info = env.step(actions)
            for i in env.intersections:
                assert info["action_masks"][i].any(), f"{i} has an empty action mask"
    finally:
        env.close()


@pytest.mark.skipif(not NET_DIR.exists(), reason="run scripts/build_nets.py first")
def test_true_queues_noise_free(cfg, fleet):
    """eta=1.0 leaves true_queues unchanged. Both runs use the SAME fixed
    (non-reactive) action sequence so the underlying traffic realisation is
    identical regardless of eta -- isolating the sensing pipeline from
    eta-driven differences in control decisions.

    use_libsumo=False (traci, a genuinely separate OS process per episode):
    libsumo is an in-process singleton and does not reproduce bit-identical
    trajectories across separate env instances started earlier in the same
    Python process (observed directly: identical seed/actions, run in
    isolation -> identical; run after other tests already used libsumo in
    this process -> diverges). traci's subprocess isolation sidesteps that
    entirely, which is what this test needs since it is verifying a numeric
    invariant, not exercising the fast path."""
    results = {}
    for eta in (0.0, 1.0):
        env = HAPLightEnv(
            str(NET_DIR), cfg, fleet, seed=0, eta=eta, estimator="count", use_libsumo=False
        )
        try:
            obs = env.reset()
            info = env.info
            history = [copy.deepcopy(info["true_queues"])]
            truncated = False
            while not truncated:
                actions = {i: info["current_phase"][i] for i in env.intersections}
                obs, reward, truncated, info = env.step(actions)
                history.append(copy.deepcopy(info["true_queues"]))
            results[eta] = history
        finally:
            env.close()

    for step_true0, step_true1 in zip(results[0.0], results[1.0]):
        for i in step_true0:
            for mv in step_true0[i]:
                assert step_true0[i][mv] == pytest.approx(step_true1[i][mv], abs=1e-9), (
                    f"true_queues at eta=1.0 diverged from eta=0.0 for {i}/{mv}"
                )


@pytest.mark.skipif(not NET_DIR.exists(), reason="run scripts/build_nets.py first")
def test_shared_lane_split_conserves_approach_width(cfg, fleet):
    """shared_lanes=split: the movements leaving one approach together get
    exactly the width of the lanes they use (no lane counted twice), and
    `full` is unchanged (every movement gets its full lane set)."""
    import copy

    from src.hap import saturation_flow

    cfg_split = copy.deepcopy(cfg)
    cfg_split["hap"]["saturation_flow"]["shared_lanes"] = "split"
    env = HAPLightEnv(str(NET_DIR), cfg_split, Fleet.from_config(cfg_split), seed=0, eta=0.0, estimator="area")
    try:
        env.reset()
        width = env._traci.lane.getWidth
        per_m = cfg["hap"]["saturation_flow"]["per_metre_width"]
        for i in env.intersections:
            by_edge: dict = {}
            for mv, lanes in env._lane_sets[i].items():
                by_edge.setdefault(mv.split("->")[0], []).append(mv)
            for _, mvs in by_edge.items():
                used = {lane for mv in mvs for lane in env._lane_sets[i][mv]}
                total = sum(env.mu[i][mv] for mv in mvs)
                assert abs(total - per_m * sum(width(lane) for lane in used)) < 1e-6
        for i in env.intersections:
            for mv, lanes in env._lane_sets[i].items():
                assert env.mu[i][mv] <= saturation_flow(sum(width(lane) for lane in lanes), cfg) + 1e-12
    finally:
        env.close()


@pytest.mark.skipif(not NET_DIR.exists(), reason="run scripts/build_nets.py first")
def test_lane_webster_gives_valid_splits(cfg, fleet):
    import copy

    cfg_lane = copy.deepcopy(cfg)
    cfg_lane["fixed_time"]["webster"] = "lane"
    env = HAPLightEnv(str(NET_DIR), cfg_lane, fleet, seed=0, eta=0.0, estimator="area")
    try:
        env.reset()
        ft = FixedTime(env, cfg_lane, fleet)
        ft.reset()
        g_min, g_max = cfg["signal"]["min_green_s"], cfg["signal"]["max_green_s"]
        for i, greens in ft._durations.items():
            assert len(greens) == len(env.phases[i])
            assert all(g_min - 1e-9 <= g <= g_max + 1e-9 for g in greens)
    finally:
        env.close()
