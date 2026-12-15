"""Lane-closure incident (src/stress.py, HAPLightEnv(incident=...)), decision 0016."""
import copy
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pyarrow  # noqa: E402,F401  (before libsumo on Windows)

from src.stress import INCIDENT_PREFIX, pick_edge, scheduled_flow_per_edge  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
NET_DIR = ROOT / "nets" / "arterial5"
CFG_PATH = ROOT / "configs" / "default.yaml"


def test_pick_edge_ties():
    flow = {"a": 10.0, "b": 10.0, "c": 9.0}
    assert pick_edge(["c", "b", "a"], flow, {"a": 5.0, "b": 7.0, "c": 99.0}) == "b"
    assert pick_edge(["c", "b", "a"], flow, {"a": 7.0, "b": 7.0}) == "a"
    assert pick_edge(["c"], {}, {}) == "c"
    with pytest.raises(ValueError):
        pick_edge([], flow, {})


def test_scheduled_flow_uses_given_router(tmp_path):
    rou = tmp_path / "r.rou.xml"
    rou.write_text(
        '<routes>'
        '<flow id="f0" from="x" to="y" begin="0" end="1800" vehsPerHour="100"/>'
        '<flow id="f1" from="x" to="y" begin="1800" end="3600" vehsPerHour="300"/>'
        '<flow id="f2" from="z" to="y" begin="0" end="3600" vehsPerHour="60"/>'
        '</routes>', encoding="utf-8")
    calls = []

    def router(a, b):
        calls.append((a, b))
        return {"x": ["x", "m", "y"], "z": ["z", "m", "y"]}[a]

    f = scheduled_flow_per_edge(rou, router)
    assert f == pytest.approx({"x": 200.0, "m": 260.0, "y": 260.0, "z": 60.0})
    assert calls == [("x", "y"), ("z", "y")]  # one route per OD pair


@pytest.mark.skipif(not NET_DIR.exists(), reason="run scripts/build_nets.py first")
def test_incident_car_blocks_kerb_lane_and_is_not_a_trip():
    from src.controllers import MaxPressure
    from src.env import HAPLightEnv
    from src.hap import Fleet

    cfg = copy.deepcopy(yaml.safe_load(CFG_PATH.read_text(encoding="utf-8")))
    cfg["demand"]["episode_length_s"] = 300.0
    inc = dict(cfg["stress"]["incident"], edge="auto", start_s=60.0, duration_s=120.0)
    env = HAPLightEnv(str(NET_DIR), cfg, Fleet.from_config(cfg), seed=1, incident=inc)
    try:
        obs = env.reset()
        st = env.incident_state()
        edge = st["edge"]
        # signal-to-signal arterial link (both ends are intersections)
        a, b = edge.rsplit("_n", 1)[0], "n" + edge.rsplit("_n", 1)[1]
        assert a in env.intersections and b in env.intersections
        ctl = MaxPressure(env)
        ctl.reset()
        info = env.info
        tr = env._traci
        arrived = []
        tick = env._tick_vehicles

        def logged_tick():
            arrived.extend(tr.simulation.getArrivedIDList())
            tick()

        env._tick_vehicles = logged_tick
        seen_stopped = False
        done = False
        while not done:
            obs, _, done, info = env.step(ctl.act(obs, info))
            ids = [v for v in tr.vehicle.getIDList() if v.startswith(INCIDENT_PREFIX)]
            if ids:
                lane = f"{edge}_{cfg['stress']['incident']['lane_index']}"
                assert tr.vehicle.getLaneID(ids[0]) == lane
                expected = tr.lane.getLength(lane) - cfg["stress"]["incident"]["dist_from_stopline_m"]
                if tr.vehicle.getSpeed(ids[0]) == 0.0:
                    seen_stopped = True
                    assert abs(tr.vehicle.getLanePosition(ids[0]) - expected) < 1.0
                assert env.in_network_count() == tr.vehicle.getIDCount() - 1
            else:
                assert env.in_network_count() == tr.vehicle.getIDCount()
        st = env.incident_state()
        assert seen_stopped
        assert st["added_s"] == 60.0
        assert st["inserted_s"] is not None and st["removed_s"] is not None
        assert st["removed_s"] - st["inserted_s"] >= 120.0
        trips = env.completed_trips()
        assert INCIDENT_PREFIX + "0" in arrived
        assert len(trips) == len(arrived) - 1  # every arrival is a trip except the incident car
        assert all(not k.startswith(INCIDENT_PREFIX) for k in env._vehicle_shadow)
    finally:
        env.close()
