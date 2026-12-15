"""G02 gate rules (experiments/G02_fidelity_gate/analysis.py) on synthetic inputs."""
import importlib.util
import json
import math
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("g02_analysis", ROOT / "experiments" / "G02_fidelity_gate" / "analysis.py")
g02 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g02)
PARAMS = json.loads((ROOT / "experiments" / "G02_fidelity_gate" / "gate.json").read_text(encoding="utf-8"))


def _ctrl(delays, deadlock=None, unserved=None):
    n = len(delays)
    return {"delay_timeloss": list(delays), "deadlock": deadlock or [0.0] * n,
            "unserved_demand": unserved or [0.0] * n, "tp": [1000.0] * n}


def test_file_ratios_inf_and_anchor_drop():
    raw = {"MaxPressure": _ctrl([10, 20, 30], deadlock=[0, 0, 1]),
           "X": _ctrl([12, 10, 5], unserved=[1, 0, 0])}
    ratios, dropped = g02.file_ratios(raw, "X", "MaxPressure", "delay_timeloss")
    assert dropped == [2]                       # anchor deadlocked on file 2
    assert math.isinf(ratios[0]) and ratios[1] == 0.5


def test_learning_check_and_com_mp_exemption():
    log = pd.DataFrame({"iteration": range(15), "mean_return": [-10.0] * 5 + [-5.0] * 10})
    assert g02.learning_check(log, 5, 10, None)["learning_pass"]
    flat = pd.DataFrame({"iteration": range(15), "mean_return": [-5.0] * 15, "actor_fraction": [0.01] * 15})
    assert not g02.learning_check(flat, 5, 10, None)["learning_pass"]
    out = g02.learning_check(flat, 5, 10, 0.05)
    assert out["exempt"] and out["learning_pass"]
    short = pd.DataFrame({"iteration": range(4), "mean_return": [1.0, 2.0, 3.0, 4.0]})
    assert not g02.learning_check(short, 5, 10, None)["learning_pass"]


def test_gate_end_to_end(tmp_path):
    for map_name, mp_delays in (("grid4x4", [40.0] * 4), ("arterial4x4", [400.0] * 4)):
        raw = {"MaxPressure": _ctrl(mp_delays),
               "MPLight": _ctrl([d * 1.3 for d in mp_delays]),            # r 1.30: passes 1.34/1.22 + 0.15
               "IPPO": _ctrl([d * 1.0 for d in mp_delays], deadlock=[1, 1, 1, 0])}  # median r = inf
        (tmp_path / f"{map_name}.json").write_text(json.dumps({"etas": [0.0], "raw": {"0.0": raw}}))
        pd.DataFrame({"iteration": range(15), "mean_return": list(range(15))}).to_csv(
            tmp_path / f"{map_name}_log.csv", index=False)
    manifest = {m: {"evaluation": f"{m}.json",
                    "train_logs": {"MPLight": f"{m}_log.csv", "IPPO": f"{m}_log.csv"}}
                for m in ("grid4x4", "arterial4x4")}
    df = g02.gate(manifest, tmp_path, PARAMS).set_index(["map", "method"])
    assert df.loc[("grid4x4", "MPLight"), "gate_pass"] and df.loc[("arterial4x4", "MPLight"), "passes_all_maps"]
    assert not df.loc[("grid4x4", "IPPO"), "ranking_pass"]
    assert df.loc[("grid4x4", "PressLight"), "status"] == "not evaluated"


def test_manifest_glob_must_match_once(tmp_path):
    import pytest
    (tmp_path / "a" / "run_1").mkdir(parents=True)
    (tmp_path / "a" / "run_1" / "train_log.csv").write_text("x")
    assert g02._path(tmp_path, "a/*/train_log.csv").name == "train_log.csv"
    (tmp_path / "a" / "run_2").mkdir()
    (tmp_path / "a" / "run_2" / "train_log.csv").write_text("x")
    with pytest.raises(FileNotFoundError):
        g02._path(tmp_path, "a/*/train_log.csv")
