"""E4's 15-min surge in scripts/build_nets.py (demand.surge, opt-in --surge)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import itertools

from scripts.build_nets import _PEAK_MULTIPLIERS, demand_segments

SURGE = {"start_s": 1800, "duration_s": 900, "multiplier": 2.0}


def test_no_surge_is_the_six_buckets():
    segs = demand_segments(3600, None)
    assert segs == [(600 * b, 600 * (b + 1), m) for b, m in enumerate(_PEAK_MULTIPLIERS)]


def test_surge_scales_only_its_window_and_tiles_the_episode():
    base = demand_segments(3600, None)
    segs = demand_segments(3600, SURGE)
    assert segs[0][0] == 0 and segs[-1][1] == 3600
    assert all(a[1] == b[0] for a, b in itertools.pairwise(segs))
    for b, e, m in segs:
        orig = next(mm for bb, ee, mm in base if bb <= b and e <= ee)
        inside = 1800 <= b and e <= 2700
        assert m == pytest.approx(orig * (2.0 if inside else 1.0))
    extra = sum((e - b) * m for b, e, m in segs) - sum((e - b) * m for b, e, m in base)
    # bucket 4 (0.9) fully inside, half of bucket 5 (1.3) inside
    assert extra == pytest.approx(600 * 0.9 + 300 * 1.3)


def test_surge_window_must_fit():
    with pytest.raises(AssertionError):
        demand_segments(3600, {"start_s": 3000, "duration_s": 900, "multiplier": 2.0})
