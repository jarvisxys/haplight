"""scripts/report.py: paper tables from synthetic analysis outputs."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import report  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("e01_analysis", ROOT / "experiments" / "E01_main_comparison" / "analysis.py")
e01 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(e01)

CFG = {"evaluation": {"alpha": 0.05, "mpe_att_relative": 0.02, "mpe_aql_relative": 0.05,
                      "bootstrap_resamples": 300}}


def _ctrl(att):
    n = len(att)
    return {"att": list(map(float, att)), "aql": [a / 10 for a in att], "tp": [1000.0] * n,
            "deadlock": [0.0] * n, "unserved_demand": [0.0] * n, "in_network_end": [5.0] * n}


def _e01_outputs(d: Path) -> None:
    rng = np.random.default_rng(0)
    seeds = list(range(30))
    evals = {}
    for s in range(3):
        ours = rng.normal(100, 2, 30)
        raw = {"HAPLight-RL": _ctrl(ours), "MaxPressure": _ctrl(ours * 1.03),
               "GreedyHAP": _ctrl(ours * 1.005), "FixedTime": _ctrl(ours * 1.2), "MPLight": _ctrl(ours * 1.04)}
        evals[str(s)] = {"seeds": seeds, "raw": {"0.6": raw, "0.0": raw}}
    d.mkdir(parents=True)
    e01.tests(evals, "s1", CFG, np.random.default_rng(1)).to_csv(d / "e01_tests.csv", index=False)
    e01.safety(evals, "s1").to_csv(d / "e01_safety.csv", index=False)
    e01.levels(evals, "s1").to_csv(d / "e01_levels.csv", index=False)


def test_e1_tables(tmp_path):
    _e01_outputs(tmp_path / "runs" / "server" / "E01" / "analysis")   # found under server/
    written, skipped = report.build(tmp_path / "runs", tmp_path / "out", CFG)
    assert {"e1_main_s1_eta06", "e1_main_s1_eta00", "e1_hypotheses"} <= set(written)
    main = (tmp_path / "out" / "e1_main_s1_eta06.tex").read_text(encoding="utf-8")
    lines = [ln for ln in main.splitlines() if ln.endswith(r"\\")]
    names = [ln.split(" & ")[0] for ln in lines[1:]]
    assert names == ["FixedTime", "MaxPressure", "GreedyHAP", "MPLight", r"\textbf{HAPLight-RL}"]
    ft = next(ln for ln in lines if ln.startswith("FixedTime"))
    assert r"$^{\dagger}$$^{*}$" in ft                          # significant and >= MPE
    gh = next(ln for ln in lines if ln.startswith("GreedyHAP"))
    assert r"$^{*}$" not in gh                                  # ~0.5 %: below the MPE
    assert "0/90" in ft                                         # deadlock count out of n
    hyp = (tmp_path / "out" / "e1_hypotheses.tex").read_text(encoding="utf-8")
    assert "H2c" in hyp and "H2a" in hyp and "H2b" in hyp
    assert any("E06" in s for s in skipped) and any("G02" in s for s in skipped)


def test_formatting():
    assert report.num(-1.234) == "$-$1.2" and report.num(float("inf")) == "--"
    assert report.pct_ci(0.05, 0.01, -0.002) == "5.0 [1.0, $-$0.2]"
    assert report.tex("a_b & 5%") == r"a\_b \& 5\%"
    assert report.order_methods(["X", "HAPLight-RL", "FixedTime"]) == ["FixedTime", "HAPLight-RL", "X"]


def test_g02_and_e6(tmp_path):
    g = tmp_path / "runs" / "G02" / "gate"
    g.mkdir(parents=True)
    pd.DataFrame([{"map": "grid4x4", "method": "MPLight", "r_pub": 1.34, "r": 0.75, "gate_pass": True},
                  {"map": "grid4x4", "method": "IPPO", "r_pub": 1.26, "r": float("inf"), "gate_pass": False}]
                 ).to_csv(g / "gate.csv", index=False)
    e = tmp_path / "runs" / "E06" / "analysis"
    e.mkdir(parents=True)
    pd.DataFrame([{"scheme": "hcm", "quantity": "nu", "pooled": 0.033, "seed_mean": 0.042,
                   "ci_lo": 0.021, "ci_hi": 0.063}]).to_csv(e / "e06_budget.csv", index=False)
    written, _ = report.build(tmp_path / "runs", tmp_path / "out", CFG)
    assert {"g02_gate", "e6_budget"} <= set(written)
    gate = (tmp_path / "out" / "g02_gate.tex").read_text(encoding="utf-8")
    assert "MPLight & 0.75 (1.34) & pass" in gate and "IPPO & -- (1.26) & fail" in gate
    bud = (tmp_path / "out" / "e6_budget.tex").read_text(encoding="utf-8")
    assert "0.033 (0.042 [0.021, 0.063])" in bud
