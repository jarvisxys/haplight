"""E4 analysis (experiments/E04_deadlock_power/analysis.py) on synthetic inputs."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("e04_analysis", ROOT / "experiments" / "E04_deadlock_power" / "analysis.py")
e04 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e04)


def test_wilson_zero_of_100():
    lo, hi = e04.wilson(0, 100)
    assert lo < 1e-12 and abs(hi - 0.037) < 0.001          # the n = 100 bound in decision 0021


def test_mcnemar_one_sided_and_no_discordant():
    a = np.array([False] * 20 + [True] * 1)
    b = np.array([True] * 10 + [False] * 10 + [True])
    a_only, b_only, p = e04.mcnemar_less(a, b)
    assert (a_only, b_only) == (0, 10) and p < 0.001
    assert e04.mcnemar_less(np.zeros(5, bool), np.zeros(5, bool))[2] == 1.0


def test_newcombe_contains_difference():
    rng = np.random.default_rng(0)
    a, b = rng.random(200) < 0.05, rng.random(200) < 0.15
    d, lo, hi = e04.newcombe_paired(a, b)
    assert lo < d < hi and -1 <= lo and hi <= 1


def test_comparisons_pairs_on_seed():
    rows = []
    for seed in range(30):
        for drv, dl in (("GreedyHAP-SA", 0), ("MaxPressure", int(seed < 6)), ("GreedyHAP", 0),
                        ("HAPLight-RL", 0), ("HAPLight-RL-unconstrained", 0)):
            rows.append({"scenario": "s1", "condition": "vc1.05", "seed": seed, "driver": drv,
                         "deadlock": dl, "spillback_share": 0.01 * dl})
    df = e04.comparisons(pd.DataFrame(rows), 200, np.random.default_rng(1)).set_index(["method", "comparator"])
    r = df.loc[("GreedyHAP-SA", "MaxPressure")]
    assert r["b_only"] == 6 and r["a_only"] == 0 and r["p"] < 0.05 and r["spill_diff"] < 0
    assert df.loc[("HAPLight-RL", "HAPLight-RL-unconstrained"), "no_deadlock_observed"]
