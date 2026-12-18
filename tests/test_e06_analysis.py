"""E6 analysis and job list on synthetic episodes and calibration output (no SUMO)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


A = _load("e06_analysis", "experiments/E06_weight_vector/analysis.py")
J = _load("e06_jobs", "experiments/E06_weight_vector/make_jobs.py")
CFG = {"evaluation": {"bootstrap_resamples": 300, "alpha": 0.05, "mpe_att_relative": 0.02}}
SEEDS = list(range(4000, 4030))


def _episodes(att: dict, dead: dict | None = None) -> pd.DataFrame:
    """att: arm -> mean ATT; arm is (weights, estimator) for GreedyHAP or a driver name."""
    rng = np.random.default_rng(5)
    rows = []
    for sc in ("s1", "s2", "s3"):
        for eta in (0.0, 0.6):
            for arm, mu in att.items():
                if arm == "FixedTime" and eta != 0.0:
                    continue
                if isinstance(arm, str):
                    drv, rest = (arm.split("/") + ["area"])[:2]
                    w, e = "hcm", rest
                else:
                    drv, (w, e) = "GreedyHAP", arm
                for k, s in enumerate(SEEDS):
                    rows.append({"scenario": sc, "condition": "vc0.85", "seed": s, "driver": drv, "eta": eta,
                                 "weight_scheme": w, "estimator": e,
                                 "att": mu * (1 + 0.005 * rng.standard_normal()), "aql_veh": 100.0, "pwd": 50.0,
                                 "tp": 1000.0, "awt_twowheeler": 30.0, "unserved_demand": 0.0,
                                 "deadlock": float(dead is not None and arm in dead and k in dead[arm])})
    return pd.DataFrame(rows)


def test_job_list_shape():
    jobs, man = J.build("/runs", 8)
    assert len(jobs) == 1 + 3 * 2 * 4                                  # calibrate + 24 episode jobs
    cmds = dict(jobs)
    assert sum("MaxPressure" in c for c in cmds.values()) == 12          # hcm arms (one anchor per estimator)
    assert sum("FixedTime" in c for c in cmds.values()) == 3             # eta 0 only
    assert "weights_area.yaml" in cmds["e06_s2_area_count_eta0.6"] and "--estimator count" in cmds["e06_s2_area_count_eta0.6"]
    assert "weights_area.yaml" not in cmds["e06_s2_hcm_area_eta0.6"]
    assert len(man["episodes"]) == 24


def test_hcm_better_and_estimator_equivalent():
    att = {("hcm", "area"): 300.0, ("area", "area"): 330.0, ("hcm", "count"): 300.5, ("area", "count"): 331.0,
           "MaxPressure/area": 320.0, "MaxPressure/count": 318.0, "FixedTime": 400.0}
    res = A.part2(_episodes(att), CFG, np.random.default_rng(0))
    t = res["tests"]
    assert len(t) == 12
    w = t[t.contrast == "weights"]
    assert (w.verdict == "first better").all() and (w.median_rel > 0.05).all()
    e = t[t.contrast == "estimator"]
    assert (e.verdict == "equivalent").all()
    i = res["interaction"]
    assert (i.ci_lo < 0.01).all() and (i.ci_hi > -0.01).all()       # no interaction built in
    tab = res["table"]
    assert set(tab.arm) >= {"hcm/area", "area/area", "MaxPressure/area", "MaxPressure/count", "FixedTime"}


def test_failed_arm_takes_worst_rank():
    att = {("hcm", "area"): 300.0, ("area", "area"): 300.0, ("hcm", "count"): 300.0, ("area", "count"): 300.0,
           "MaxPressure/area": 320.0, "MaxPressure/count": 320.0}
    res = A.part2(_episodes(att, dead={("area", "area"): range(20)}), CFG, np.random.default_rng(0))
    w = res["tests"][res["tests"].contrast == "weights"]
    assert (w.n_failed_second == 20).all() and (w.verdict == "first better").all()
    tab = res["table"]
    assert (tab[tab.arm == "area/area"].deadlock_k == 20).all()


def test_budget_from_calibration():
    def c1(med, p1, p99):
        return {"median": med, "p1": p1, "p99": p99}
    seeds = ["0", "1", "2", "3", "4"]
    rng = np.random.default_rng(1)
    cal = {"c1": {"hcm": {"per_seed": {s: c1(0.86, 0.82 + 0.002 * rng.random(), 0.90) for s in seeds}},
                  "area": {"per_seed": {s: c1(1.0, 1.0, 1.0) for s in seeds}}},
           "c2": {"per_seed": {s: {"rows": [{"hcm_pcu_per_s": 2.6 + 0.02 * k + 0.001 * rng.random(),
                                             "area_units_per_s": 2.2 - 0.03 * k + 0.001 * rng.random()}
                                            for k in range(5)]} for s in seeds}},
           "derived": {"hcm": {"eps_calibrated": 0.05, "nu_a5": 0.03, "total_capacity_loss": 0.08},
                       "area": {"eps_calibrated": 0.0, "nu_a5": 0.1, "total_capacity_loss": 0.1}}}
    df, verdict = A.part1(cal, 0.05)
    assert verdict["tradeoff_supported"]
    row = df[(df.scheme == "area") & (df.quantity == "eps_cal")].iloc[0]
    assert abs(row.seed_mean) < 1e-12
    assert len(df) == 6


def test_uvh26_composition_ratios():
    U = _load("e06_uvh", "experiments/E06_weight_vector/uvh26_composition.py")
    import yaml
    from src.hap import Fleet
    cfg = yaml.safe_load((ROOT / "configs" / "default.yaml").read_text())
    cats = [{"id": 1, "name": "Two-wheeler"}, {"id": 2, "name": "Sedan"}, {"id": 3, "name": "Bus"},
            {"id": 4, "name": "Others"}]
    images = [{"id": k} for k in range(3)]
    ann = [{"image_id": 0, "category_id": 1}] * 6 + [{"image_id": 1, "category_id": 2}] * 6 + \
          [{"image_id": 2, "category_id": 1}] * 3 + [{"image_id": 2, "category_id": 3}] * 3 + \
          [{"image_id": 2, "category_id": 4}] * 4
    n = U.frame_counts({"categories": cats, "images": images, "annotations": ann})
    assert n.sum() == 18 and n[2].sum() == 6                             # "Others" dropped
    area = U.ratios(Fleet.from_config(cfg, weight_scheme="area"), n)
    assert np.allclose(area, 1.0)                                        # area weights: exact
    hcm = U.ratios(Fleet.from_config(cfg, weight_scheme="hcm"), n)
    assert hcm.min() < 1.0 < hcm.max()                                   # 2W-only and car-only frames straddle 1
