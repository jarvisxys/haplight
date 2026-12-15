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
                    assert "g" in green, "S1 programs have permissive turns"
                else:
                    assert set(green) <= {"G", "r"}, "default: whole phase at priority"
                assert len(yellow) == len(green)
                assert all((g in "Gg") == (y == "y") for g, y in zip(green, yellow))
            assert set(env._all_red_string(i)) <= {"r", "s"}
            applied = env._traci.trafficlight.getRedYellowGreenState(i)
            assert applied == env._phase_state_string(i, env.info["current_phase"][i])
    finally:
        env.close()
