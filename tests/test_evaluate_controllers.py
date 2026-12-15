"""
Every extra classical column of scripts/evaluate_policy.py (--add-controller)
runs a short S1 episode through the same run_episode the evaluations use and
returns the metric and end-state keys (E1 draft: SOTL, Efficient-MP,
Advanced-MP join CABP and FixedTime-mean).
"""
import copy
import sys
from pathlib import Path

import pyarrow  # noqa: F401  # before libsumo on Windows (CLAUDE.md)
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts import evaluate_policy as ev  # noqa: E402
from src.config import load_config  # noqa: E402

NET_DIR = ROOT / "nets" / "arterial5"


@pytest.mark.skipif(not NET_DIR.exists(), reason="run scripts/build_nets.py first")
@pytest.mark.parametrize("name", ev.ADD_CONTROLLERS)
def test_add_controller_runs(name):
    cfg = copy.deepcopy(load_config(ROOT / "configs" / "default.yaml", []))
    cfg["demand"]["episode_length_s"] = 300.0
    m = ev.run_episode(name, cfg, str(NET_DIR), seed=0, eta=0.0, policy_state_dict=None, B=None,
                       filter_kwargs=None)
    assert m["tp"] > 0
    for key in ev.END_KEYS + ["att", "aql", ev.GRIDLOCK_KEY]:
        assert key in m, key
