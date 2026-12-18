"""
Pure-Python unit tests for src/metrics.py's standalone diagnostics (no SUMO
needed) -- composition_dispersion (Phase 1b) and spillback_stats (Phase 1c).

Run:  pytest tests/test_metrics.py -v
"""
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import metrics  # noqa: E402


# ---------------------------------------------------------------------------
# composition_dispersion
# ---------------------------------------------------------------------------


def test_composition_dispersion_identical_movements_is_zero():
    comp = {
        "a": {"car": 10.0, "bus": 2.0},
        "b": {"car": 5.0, "bus": 1.0},
    }
    assert metrics.composition_dispersion(comp) == 0.0


def test_composition_dispersion_disjoint_classes_is_one():
    comp = {
        "a": {"car": 10.0},
        "b": {"bus": 10.0},
    }
    assert metrics.composition_dispersion(comp) == 1.0


def test_composition_dispersion_nan_below_two_movements():
    assert math.isnan(metrics.composition_dispersion({}))
    assert math.isnan(metrics.composition_dispersion({"a": {"car": 5.0}}))
    # a movement with zero mass doesn't count toward the "at least 2" floor
    assert math.isnan(
        metrics.composition_dispersion({"a": {"car": 5.0}, "b": {"car": 0.0}})
    )


# ---------------------------------------------------------------------------
# spillback_stats
# ---------------------------------------------------------------------------


def test_spillback_stats_empty_history():
    r = metrics.spillback_stats([], {}, decision_interval_s=5.0)
    assert math.isnan(r["frac_steps_any_over_threshold"])
    assert r["spillback_events"] == 0
    assert r["upstream_blocked_s"] == 0.0


def test_spillback_stats_never_over_threshold():
    storage = {"i0": {"m0": 100.0}}
    history = [{"i0": {"m0": 10.0}}, {"i0": {"m0": 20.0}}]
    r = metrics.spillback_stats(history, storage, decision_interval_s=5.0)
    assert r["frac_steps_any_over_threshold"] == 0.0
    assert r["spillback_events"] == 0
    assert r["upstream_blocked_s"] == 0.0


def test_spillback_stats_counts_transitions_not_dwell_time():
    """A movement sitting at/above 100% storage for 3 consecutive steps is
    ONE spillback event (one crossing-in), not three -- dwell time is
    reported separately via upstream_blocked_s."""
    storage = {"i0": {"m0": 10.0}}
    history = [
        {"i0": {"m0": 5.0}},    # 50% -- below threshold
        {"i0": {"m0": 9.5}},    # 95% -- over the 0.9 threshold, not full
        {"i0": {"m0": 10.0}},   # 100% -- full, crossing in: event #1
        {"i0": {"m0": 11.0}},   # still full (dwell)
        {"i0": {"m0": 4.0}},    # drops back below
        {"i0": {"m0": 10.0}},   # full again: event #2 (a new crossing)
    ]
    r = metrics.spillback_stats(history, storage, decision_interval_s=5.0)
    assert r["spillback_events"] == 2
    assert r["upstream_blocked_s"] == 3 * 5.0  # steps 3, 4, 6 were at >=100%
    assert r["frac_steps_any_over_threshold"] == 4 / 6  # steps 2,3,4,6 were >=90%


def test_spillback_stats_any_over_threshold_is_network_wide_per_step():
    """frac_steps_any_over_threshold is ONE scalar per step (true if ANY
    movement qualifies), not averaged per movement."""
    storage = {"i0": {"m0": 10.0, "m1": 10.0}}
    history = [
        {"i0": {"m0": 9.5, "m1": 0.0}},   # m0 over threshold -> step counts
        {"i0": {"m0": 0.0, "m1": 0.0}},   # neither -> step doesn't count
    ]
    r = metrics.spillback_stats(history, storage, decision_interval_s=5.0)
    assert r["frac_steps_any_over_threshold"] == 0.5


def test_spillback_stats_zero_or_missing_storage_is_skipped_not_divzero():
    storage = {"i0": {"m0": 0.0}}
    history = [{"i0": {"m0": 5.0, "m1": 1.0}}]  # m1 has no storage entry at all
    r = metrics.spillback_stats(history, storage, decision_interval_s=5.0)
    assert r["frac_steps_any_over_threshold"] == 0.0
    assert r["spillback_events"] == 0


def test_compute_per_class_awt():
    import numpy as np
    import yaml
    from src import metrics as M
    from src.hap import Fleet

    cfg = yaml.safe_load((Path(__file__).resolve().parents[1] / "configs" / "default.yaml").read_text(encoding="utf-8"))
    fleet = Fleet.from_config(cfg)
    trips = [
        {"travel_time": 100, "waiting": 10, "timeloss": 20, "vclass": "twowheeler"},
        {"travel_time": 100, "waiting": 30, "timeloss": 20, "vclass": "twowheeler"},
        {"travel_time": 100, "waiting": 50, "timeloss": 20, "vclass": "bus"},
    ]
    m = M.compute(trips, [{"a": 1.0}], fleet, cfg, gmax_activation_rate=0.0)
    assert m["awt_twowheeler"] == 20 and m["n_trips_twowheeler"] == 2
    assert m["awt_bus"] == 50 and m["n_trips_bus"] == 1
    assert m["n_trips_car"] == 0 and np.isnan(m["awt_car"])
    assert m["awt"] == 30


def test_compute_att_ins_adds_insertion_delay():
    import yaml
    from src import metrics as M
    from src.hap import Fleet

    cfg = yaml.safe_load((Path(__file__).resolve().parents[1] / "configs" / "default.yaml").read_text(encoding="utf-8"))
    fleet = Fleet.from_config(cfg)
    trips = [
        {"travel_time": 100, "waiting": 0, "timeloss": 0, "vclass": "car", "depart_delay": 30.0},
        {"travel_time": 200, "waiting": 0, "timeloss": 0, "vclass": "car", "depart_delay": 0.0},
        {"travel_time": 300, "waiting": 0, "timeloss": 0, "vclass": "car"},  # field absent: 0
    ]
    m = M.compute(trips, [{"a": 1.0}], fleet, cfg, gmax_activation_rate=0.0)
    assert m["att"] == 200
    assert m["att_ins"] == 210
