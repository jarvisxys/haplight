"""Opt-in signal-state model (env `preserve_link_states`, diagnostic D04)."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.env import HAPLightEnv  # noqa: E402
from src.hap import Fleet  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "configs" / "default.yaml").read_text())
NET = ROOT / "nets" / "arterial5"


@pytest.mark.parametrize("preserve", [False, True])
def test_phase_strings(preserve):
    if not NET.exists():
        pytest.skip("run scripts/build_nets.py first")
    cfg = copy.deepcopy(CFG)
    cfg["demand"]["episode_length_s"] = 60.0
    env = HAPLightEnv(str(NET), cfg, Fleet.from_config(cfg), seed=0, preserve_link_states=preserve)
    try:
        env.reset()
        for i in env.intersections:
            for p in range(len(env.phases[i])):
                green = env._phase_state_string(i, p)
                yellow = env._phase_state_string(i, p, char="y")
                if preserve:
                    assert green == env._phase_orig_state[i][p]
                else:
                    assert set(green) <= {"G", "r"}, "default: whole phase at priority"
                # decision 0012: S1 is built with protected phasing, so both models agree
                assert set(env._phase_orig_state[i][p]) <= {"G", "r"}
                assert green == env._phase_orig_state[i][p]
                assert len(yellow) == len(green)
                assert all((g in "Gg") == (y == "y") for g, y in zip(green, yellow))
            assert set(env._all_red_string(i)) <= {"r", "s"}
            applied = env._traci.trafficlight.getRedYellowGreenState(i)
            assert applied == env._phase_state_string(i, env.info["current_phase"][i])
    finally:
        env.close()


RESCO_ART = Path("D:/haplight-data/datasets/resco/run/arterial4x4")


def test_default_model_refuses_permissive_links():
    """A net whose programs have permissive 'g' links must not run under the
    all-'G' model (it would remove their yielding, decision 0012)."""
    if not RESCO_ART.exists():
        pytest.skip("RESCO arterial4x4 not on this machine (fidelity-gate data)")
    cfg = copy.deepcopy(CFG)
    cfg["demand"]["episode_length_s"] = 60.0
    env = HAPLightEnv(str(RESCO_ART), cfg, Fleet.from_config(cfg), seed=0, sublane_simulation=False)
    try:
        with pytest.raises(ValueError, match="permissive"):
            env.reset()
    finally:
        env.close()
    env = HAPLightEnv(str(RESCO_ART), cfg, Fleet.from_config(cfg), seed=0,
                      sublane_simulation=False, preserve_link_states=True)
    try:
        env.reset()
        assert any("g" in "".join(st) for st in env._phase_orig_state.values())
    finally:
        env.close()


@pytest.mark.parametrize("changed_only", [False, True])
def test_yellow_string(changed_only):
    """Default: every green link of the old phase shows yellow. Opt-in: only
    links that lose green; links green in both phases stay green."""
    env = object.__new__(HAPLightEnv)
    env.preserve_link_states = True
    env.yellow_changed_links_only = changed_only
    env._phase_orig_state = {"J": ["GGgrrs", "GrrGGs"]}
    env._current_phase_idx = {"J": 0}
    y = env._yellow_string("J", 1)
    assert y == ("Gyyrrs" if changed_only else "yyyrrs")


def test_env_profile_overlay():
    """The G02 overlay turns on the benchmark settings for every env built
    from that config, and draws the route file from the env seed."""
    from src.config import load_config

    net = Path("D:/haplight-data/datasets/resco/run/grid4x4")
    if not net.exists():
        pytest.skip("RESCO data not present")
    cfg = load_config(ROOT / "configs" / "default.yaml",
                      [ROOT / "experiments" / "G02_fidelity_gate" / "resco_grid4x4.yaml"])
    assert cfg["signal"]["min_green_s"] == 0.0 and cfg["signal"]["all_red_s"] == 0.0
    fleet = Fleet.from_config(cfg)
    env = HAPLightEnv(str(net), cfg, fleet, seed=2601)
    assert env.preserve_link_states and env.yellow_changed_links_only
    assert not env.sublane_simulation
    assert Path(env.route_file).name == "grid4x4_2.rou.xml"  # 1 + 2601 % 1300
    env = HAPLightEnv(str(net), cfg, fleet, seed=5, route_file="x.rou.xml")
    assert env.route_file == "x.rou.xml"
    assert HAPLightEnv(str(net), CFG, fleet, seed=5).route_file is None
    bad = copy.deepcopy(cfg)
    bad["env_profile"]["typo"] = 1
    with pytest.raises(KeyError):
        HAPLightEnv(str(net), bad, fleet, seed=5)
