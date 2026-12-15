"""S3 Old Madras Road layout and OD weights (decision 0010), from the committed
OSM extract (no network access needed)."""
import json
import math
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.build_nets import omr_layout, omr_od_setup
from src.hap import Fleet

EXTRACT = ROOT / "nets" / "omr4" / "osm_extract.json"


@pytest.fixture(scope="module")
def setup():
    if not EXTRACT.exists():
        pytest.skip("nets/omr4/osm_extract.json missing (scripts/extract_s3_osm.py)")
    cfg = yaml.safe_load((ROOT / "configs" / "default.yaml").read_text())
    layout = omr_layout(cfg, json.loads(EXTRACT.read_text()))
    return cfg, layout


def test_layout_matches_osm_extract(setup):
    _cfg, (nodes, _edges, lanes, entry, exit_, _stub_lanes, axis) = setup
    ext = json.loads(EXTRACT.read_text())
    signals = [n for n, v in nodes.items() if v[2] == "traffic_light"]
    assert signals == [f"n{k}" for k in range(len(ext["junctions"]))] and len(signals) == 4
    for k in range(3):
        gap = math.dist(nodes[f"n{k}"][:2], nodes[f"n{k + 1}"][:2])
        assert gap == pytest.approx(ext["junctions"][k]["gap_to_next_m"], abs=0.5)
    n_cross = sum(len(j["cross_arms"]) for j in ext["junctions"])
    assert len(entry) == len(exit_) == n_cross + 2  # cross arms + both arterial ends
    assert lanes["n0_n1"] == lanes["n1_n0"] == 2  # OSM: 2 lanes per carriageway
    assert math.hypot(*axis) == pytest.approx(1.0)


def test_od_weights_sum_to_entries_and_favour_inbound(setup):
    cfg, layout = setup
    _nodes, _edges, _l, entry, _x, _sl, _ax = layout
    fleet = Fleet.from_config(cfg)
    od_pairs, _pn, pe, _fr, _shares, w = omr_od_setup(cfg, fleet, layout, 0.5)
    assert len(od_pairs) == len(entry) * (len(entry) - 1)  # no U-turns
    assert all(p is not None for p in pe)  # every OD is routable
    assert sum(w) == pytest.approx(len(entry))
    west_end, east_end = "stub0", f"stub{len(entry) - 1}"
    wb = w[od_pairs.index((f"{east_end}_n3", f"n0_{west_end}"))]
    eb = w[od_pairs.index((f"{west_end}_n0", f"n3_{east_end}"))]
    s = cfg["scenarios"]["s3_omr"]["inbound_share"]
    assert wb / eb == pytest.approx(s / (1 - s))
