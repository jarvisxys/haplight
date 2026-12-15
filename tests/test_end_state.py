"""Decision 0014: unserved demand vs deadlock, and FixedTime's design flow."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.metrics import end_state  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
CFG = yaml.safe_load((ROOT / "configs" / "default.yaml").read_text())


def test_end_state_separates_unserved_from_deadlock():
    trips = [{"arrive": 3500.0}, {"arrive": 3100.0}]
    flowing_backlog = end_state(trips, 3600.0, pending=12, in_network=200, window_s=300)
    assert flowing_backlog["unserved_demand"] == 1.0 and flowing_backlog["deadlock"] == 0.0
    assert flowing_backlog["unserved_end"] == 12 and flowing_backlog["arrivals_last_window"] == 1
    stuck = end_state(trips, 3900.0, pending=0, in_network=150, window_s=300)
    assert stuck["deadlock"] == 1.0 and stuck["unserved_demand"] == 0.0
    empty = end_state(trips, 9000.0, pending=0, in_network=0, window_s=300)
    assert empty["deadlock"] == 0.0


@pytest.mark.parametrize("net", ["arterial5", "grid4x4", "omr4"])
def test_movement_demand_has_peak(net):
    """FixedTime designs on vph_peak (decision 0014): every movement carries
    it, at the profile's peak multiplier over its mean."""
    from scripts.build_nets import _PEAK_MULTIPLIERS

    path = ROOT / "nets" / net / "movement_demand.json"
    if not path.exists():
        pytest.skip("run scripts/build_nets.py first")
    factor = max(_PEAK_MULTIPLIERS) / (sum(_PEAK_MULTIPLIERS) / len(_PEAK_MULTIPLIERS))
    recs = [rec for mvs in json.loads(path.read_text()).values() for rec in mvs.values()]
    assert recs
    for rec in recs:
        assert rec["vph_peak"] == pytest.approx(rec["vph"] * factor)


def test_fixed_time_design_flow_validated():
    from src.controllers import FixedTime

    with pytest.raises(ValueError):
        FixedTime(env=None, cfg={"fixed_time": {"design_flow": "max"}}, fleet=None)
    assert FixedTime(env=None, cfg=CFG, fleet=None).design_flow == CFG["fixed_time"]["design_flow"]
    assert FixedTime(env=None, cfg=CFG, fleet=None, design_flow="mean").design_flow == "mean"
