"""E8 analysis on synthetic evaluation files, and the job list."""
from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.config import load_config  # noqa: E402


def _load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


A = _load("e08_analysis", "experiments/E08_sensitivity/analysis.py")
J = _load("e08_jobs", "experiments/E08_sensitivity/make_jobs.py")
CLASSES = ["twowheeler", "car", "auto", "bus", "truck"]
N = 30


def _episodes(att: np.ndarray, rng: np.random.Generator, deadlock=None) -> dict:
    n_trips = {c: rng.integers(50, 200, N).astype(float) for c in CLASSES}
    tl = {c: n_trips[c] * (att * 0.3 + rng.random(N)) for c in CLASSES}
    occ = {"twowheeler": 1.3, "car": 1.6, "auto": 2.2, "bus": 35.0, "truck": 1.5}
    pwd = sum(occ[c] * tl[c] for c in CLASSES) / sum(occ[c] * n_trips[c] for c in CLASSES)
    d = {"att": att.tolist(), "aql_veh": (att / 3).tolist(), "awt_twowheeler": (att / 5).tolist(),
         "tp": np.full(N, 2400.0).tolist(), "pwd": pwd.tolist(),
         "deadlock": (np.zeros(N) if deadlock is None else deadlock).tolist(),
         "unserved_demand": np.zeros(N).tolist()}
    for c in CLASSES:
        d[f"n_trips_{c}"] = n_trips[c].tolist()
        d[f"tl_sum_{c}"] = tl[c].tolist()
    return d


def _write(tmp: Path, rl_factor: dict, classical_shift: dict | None = None, rl_deadlock=None) -> dict:
    """rl_factor[cond] multiplies HAPLight-RL's ATT; classical ATT is fixed per test seed."""
    base = 300 + 20 * np.random.default_rng(1).random(N)
    man = {"eta": "0.6", "reference": {c: "nominal" for c in rl_factor if c != "nominal"}, "conditions": {}, "dt10": {}}
    if "comp_uvh26" in man["reference"]:
        man["reference"]["comp_uvh26"] = "comp_uniform"
    for cond, f in rl_factor.items():
        man["conditions"][cond] = {"s2": {}}
        for s in range(3):
            rng = np.random.default_rng(100 * s + 7)
            raw = {"HAPLight-RL": _episodes(base * 0.95 * f * (1 + 0.002 * s), rng,
                                            rl_deadlock if cond != "nominal" else None)}
            if s == 0:
                shift = (classical_shift or {}).get(cond, 1.0)
                crng = np.random.default_rng(99)
                for name in ("GreedyHAP", "MaxPressure", "FixedTime"):
                    raw[name] = _episodes(base * {"GreedyHAP": 1.0, "MaxPressure": 0.98, "FixedTime": 1.05}[name] * shift, crng)
            rel = f"E08/s2/{cond}/seed{s}/evaluation.json"
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / rel).write_text(json.dumps({"raw": {"0.6": raw}}), encoding="utf-8")
            man["conditions"][cond]["s2"][str(s)] = rel
    return man


def _cfg() -> dict:
    cfg = load_config(str(ROOT / "configs" / "default.yaml"))
    cfg = copy.deepcopy(cfg)
    cfg["evaluation"]["bootstrap_resamples"] = 400
    return cfg


def _row(res, cond, comp="GreedyHAP", metric="att"):
    t = res["tests"]
    return t[(t.condition == cond) & (t.comparator == comp) & (t.metric == metric)].iloc[0]


def test_job_list_counts():
    train, evals, man = J.jobs({"haplight": "tune_lr3e-4_ent0.01"})
    assert len(train) == 2 * 3
    assert len(evals) == 7 * 2 * 5 + 2 * 3
    assert sum("GreedyHAP" in c for _, c in evals) == 7 * 2 + 2
    assert all("--net-dir" in c for n, c in evals if "_comp_" in n)
    assert not any("--net-dir" in c for n, c in evals if "_equiv_" in n or "_nominal_" in n)
    assert man["reference"]["comp_uvh26"] == "comp_uniform"
    assert all("dt10.yaml" in c for n, c in evals if "dt10" in n)


def test_unchanged_condition_is_robust_and_shift_is_sensitive(tmp_path):
    man = _write(tmp_path, {"nominal": 1.0, "equiv_p20": 1.0, "comp_2w42": 1.10})
    res = A.analyse(tmp_path, man, _cfg())
    assert _row(res, "equiv_p20").verdict == "robust"
    r = _row(res, "comp_2w42")
    assert r.verdict == "sensitive" and r.delta < 0
    assert res["invariance"].identical_to_nominal.all()


def test_invariance_flags_a_changed_classical_episode(tmp_path):
    man = _write(tmp_path, {"nominal": 1.0, "equiv_m20": 1.0}, classical_shift={"equiv_m20": 1.01})
    inv = A.analyse(tmp_path, man, _cfg())["invariance"]
    assert not inv.identical_to_nominal.any()


def test_uvh26_uses_the_uniform_reference(tmp_path):
    man = _write(tmp_path, {"nominal": 1.0, "comp_uniform": 1.10, "comp_uvh26": 1.10})
    res = A.analyse(tmp_path, man, _cfg())
    r = _row(res, "comp_uvh26")
    assert r.reference == "comp_uniform" and r.verdict == "robust"
    assert _row(res, "comp_uniform").verdict == "sensitive"


def test_failed_rl_episode_takes_the_worst_rank(tmp_path):
    dl = np.zeros(N)
    dl[:20] = 1
    man = _write(tmp_path, {"nominal": 1.0, "equiv_p20": 1.0}, rl_deadlock=dl)
    res = A.analyse(tmp_path, man, _cfg())
    r = _row(res, "equiv_p20")
    assert r.delta == -np.inf and r.verdict == "sensitive"
    f = res["failures"]
    k = f[(f.condition == "equiv_p20") & (f.method == "HAPLight-RL") & (f.end_state == "deadlock")].k.iloc[0]
    assert k == 3 * 20


def test_bus_occupancy_levels(tmp_path):
    man = _write(tmp_path, {"nominal": 1.0, "equiv_p20": 1.0})
    b = A.analyse(tmp_path, man, _cfg())["bus_occupancy"]
    assert sorted(b.bus_occupancy.unique()) == [25.0, 35.0, 40.0]
    assert set(b.method) == {"HAPLight-RL", "GreedyHAP", "MaxPressure", "FixedTime"}
