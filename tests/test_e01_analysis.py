"""E1 analysis (experiments/E01_main_comparison/analysis.py) on synthetic inputs."""
import importlib.util
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("e01_analysis", ROOT / "experiments" / "E01_main_comparison" / "analysis.py")
e01 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e01)


def _ctrl(att, tp=None, deadlock=None):
    n = len(att)
    return {"att": list(map(float, att)), "aql": [a / 10 for a in att], "tp": tp or [1000.0] * n,
            "deadlock": deadlock or [0.0] * n, "unserved_demand": [0.0] * n, "in_network_end": [5.0] * n}


def _eval(seeds, ours, others):
    raw = {"MaxPressure": _ctrl([110] * len(seeds)), "HAPLight-RL": ours, **others}
    return {"seeds": seeds, "raw": {"0.6": raw}}


def test_worst_rank_and_both_failed_drop():
    ours = _ctrl([100, 100, 100, 100], deadlock=[1, 1, 0, 0])
    comp = _ctrl([120, 90, 120, 120], deadlock=[1, 0, 0, 0], tp=[1000, 1000, 900, 1000])  # file 2 stranded
    pr = e01.paired({"0": _eval([0, 1, 2, 3], ours, {"X": comp})}, "0.6", "att", "X")
    d, rel = pr["0"]
    assert d.size == 3                                   # file 0: both failed, dropped
    assert np.isneginf(d[0]) and np.isposinf(d[1]) and d[2] == 20
    assert math.isclose(rel[2], 20 / 120)
    w = e01.worst_rank_values(d)
    assert w[0] < -20 and w[1] > 20


def test_rank_biserial_and_holm():
    assert e01.rank_biserial(np.array([1.0, 2.0, 3.0])) == 1.0
    assert e01.rank_biserial(np.array([-1.0, -2.0])) == -1.0
    assert e01.holm([0.01, 0.04, 0.03]) == [0.03, 0.06, 0.06]


def test_bca_median_brackets_estimate():
    rng = np.random.default_rng(0)
    groups = [rng.normal(0.05, 0.02, 30) for _ in range(5)]
    med, lo, hi = e01.bca_median(groups, 2000, np.random.default_rng(1))
    assert lo < med < hi and 0.03 < med < 0.07


def test_h2_rules_mpe_and_learned():
    cfg = {"evaluation": {"alpha": 0.05, "mpe_att_relative": 0.02, "mpe_aql_relative": 0.05,
                          "bootstrap_resamples": 500}}
    seeds = list(range(30))
    rng = np.random.default_rng(3)
    evals = {}
    for s in range(3):
        ours = rng.normal(100, 2, 30)
        evals[str(s)] = _eval(seeds, _ctrl(ours), {
            "GreedyHAP": _ctrl(ours * 1.01 + 0.5),         # always worse, but only ~1.5 %: below MPE
            "FixedTime": _ctrl(ours * 1.10),               # 10 % worse: supported
            "IPPO": _ctrl(ours * 1.01 + 0.5),              # no MPE needed for H2b: supported
        })
    df = e01.tests(evals, "s1", cfg, np.random.default_rng(4)).set_index(["metric", "comparator"])
    assert not df.loc[("att", "GreedyHAP"), "supported"] and df.loc[("att", "GreedyHAP"), "p_holm"] < 0.05
    assert df.loc[("att", "FixedTime"), "supported"] and df.loc[("att", "FixedTime"), "hypothesis"] == "H2c"
    assert df.loc[("att", "IPPO"), "supported"] and df.loc[("att", "IPPO"), "hypothesis"] == "H2b"
    assert df.loc[("att", "MaxPressure"), "hypothesis"] == ""


def test_budget_flag(tmp_path):
    for i, slope in enumerate([0.0, 5.0, 5.0]):
        d = tmp_path / f"r{i}" / "run"
        d.mkdir(parents=True)
        it = np.arange(42)
        y = -500 + slope * it + np.random.default_rng(i).normal(0, 0.5, 42)
        pd.DataFrame({"iteration": it, "mean_return": y}).to_csv(d / "train_log.csv", index=False)
    df = e01.budget_check(tmp_path, "s1", {"HAPLight-RL": [f"r{i}/*/train_log.csv" for i in range(3)]})
    assert bool(df.loc[0, "possibly_undertrained"]) and df.loc[0, "n_runs"] == 3


def test_levels_pool_files():
    seeds = [0, 1, 2]
    evals = {"0": _eval(seeds, _ctrl([100, 102, 104]), {}), "1": _eval(seeds, _ctrl([106, 108, 110]), {})}
    df = e01.levels(evals, "s1").set_index("method")
    assert df.loc["HAPLight-RL", "n"] == 6 and df.loc["HAPLight-RL", "att_median"] == 105.0
    assert math.isclose(df.loc["HAPLight-RL", "aql_median"], 10.5)
    assert "att_ins_median" not in df.columns            # absent keys are skipped
