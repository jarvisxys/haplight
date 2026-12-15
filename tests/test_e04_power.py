"""E4 power helper (experiments/E04_deadlock_power/power.py)."""
import importlib.util
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("e04_power", ROOT / "experiments" / "E04_deadlock_power" / "power.py")
pw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pw)


def test_joint_probs_marginals_and_independence():
    p11, p10, p01, p00 = pw.joint_probs(0.05, 0.01, 0.0)
    assert p11 == pytest.approx(0.0005) and p11 + p10 == pytest.approx(0.05) and p11 + p01 == pytest.approx(0.01)
    assert sum((p11, p10, p01, p00)) == pytest.approx(1.0)
    # phi beyond the feasible maximum is clipped: p11 <= min(p1, p2)
    assert pw.joint_probs(0.05, 0.01, 1.0)[0] == pytest.approx(0.01)


def test_power_grows_with_n_and_correlation():
    assert pw.mcnemar_power(0.05, 0.01, 0.0, 400, reps=1500) > pw.mcnemar_power(0.05, 0.01, 0.0, 150, reps=1500)
    assert pw.mcnemar_power(0.05, 0.01, 0.4, 200, reps=1500) > pw.mcnemar_power(0.05, 0.01, 0.0, 200, reps=1500)


def test_phi_from_pilot_uses_only_cells_with_events():
    rows = []
    for cond, events in (("vc0.95", [(0, 0)] * 4), ("vc1.35", [(1, 1), (1, 0), (0, 0), (0, 0)])):
        for seed, (a, b) in enumerate(events):
            rows += [{"scenario": "s2", "condition": cond, "seed": seed, "driver": "MaxPressure", "deadlock": a},
                     {"scenario": "s2", "condition": cond, "seed": seed, "driver": "GreedyHAP-SA", "deadlock": b}]
    phi, n = pw.phi_from_pilot(pd.DataFrame(rows), "MaxPressure")
    assert n == 4 and phi == pytest.approx(0.57735, abs=1e-4)
