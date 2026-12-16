"""Spillback share, E4's graded safety metric (HAPLightEnv(measure_spillback=True)), decision 0019."""
import copy
import math
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pyarrow  # noqa: E402,F401  (before libsumo on Windows)

ROOT = Path(__file__).resolve().parents[1]
NET_DIR = ROOT / "nets" / "arterial5"
CFG_PATH = ROOT / "configs" / "default.yaml"


def _env(measure):
    from src.env import HAPLightEnv
    from src.hap import Fleet

    cfg = copy.deepcopy(yaml.safe_load(CFG_PATH.read_text(encoding="utf-8")))
    cfg["demand"]["episode_length_s"] = 120.0
    return HAPLightEnv(str(NET_DIR), cfg, Fleet.from_config(cfg), seed=1, measure_spillback=measure)


@pytest.mark.skipif(not NET_DIR.exists(), reason="run scripts/build_nets.py first")
def test_off_by_default():
    env = _env(False)
    try:
        env.reset()
        assert env.spillback_lanes() == [] and math.isnan(env.spillback_share())
    finally:
        env.close()


@pytest.mark.skipif(not NET_DIR.exists(), reason="run scripts/build_nets.py first")
def test_halted_vehicle_at_upstream_end_counts():
    from src.controllers import MaxPressure

    env = _env(True)
    try:
        obs = env.reset()
        lanes = env.spillback_lanes()
        edges = {ln.rsplit("_", 1)[0] for ln in lanes}
        movs = [mv.split("->") for ms in env.movements.values() for mv in ms]
        assert edges == {a for a, _ in movs} & {b for _, b in movs} and edges
        tr = env._traci
        edge = sorted(edges)[0]
        lane = f"{edge}_0"
        tr.route.add("blocker_route", [edge])
        tr.vehicle.add("blocker", "blocker_route", typeID="car_od0", departLane="0",
                       departPos="3", departSpeed="0")
        tr.vehicle.setStop("blocker", edge, pos=6.0, laneIndex=0, duration=10000.0)
        ctl = MaxPressure(env)
        ctl.reset()
        info = env.info
        present = 0
        done = False
        while not done:
            obs, _, done, info = env.step(ctl.act(obs, info))
            if "blocker" in tr.vehicle.getIDList() and tr.vehicle.getLaneID("blocker") == lane \
                    and tr.vehicle.getSpeed("blocker") < 0.1:
                present += 1
        samples, hits = env.spillback_counts()
        assert samples == 120 / env.dt
        assert present > 0 and hits[lane] == present
        assert env.spillback_share() == pytest.approx(sum(hits.values()) / (samples * len(lanes)))
    finally:
        env.close()
