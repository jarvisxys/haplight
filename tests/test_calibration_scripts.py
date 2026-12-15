"""
E0 guards for the v2 calibration scripts (decision 0004): they must be
read-only by default and dispatch one SUMO run per process. The per-process
dispatch itself is checked by tests/test_episode_isolation.py; these tests
check the read-only defaults and calibrate.py's multi-seed bookkeeping
without starting SUMO.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))


def _src(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def test_calibrate_demand_writes_config_only_on_request():
    src = _src("scripts/calibrate_demand.py")
    calls = [m.start() for m in re.finditer(r"^\s+write_back_config\(config_path, results\)", src, flags=re.M)]
    assert len(calls) == 1, "expected exactly one write_back_config call site"
    guard = src.rfind("if args.write_config:", 0, calls[0])
    assert guard != -1 and calls[0] - guard < 80, "write_back_config must sit directly under `if args.write_config:`"
    assert '"--write-config", action="store_true"' in src


def test_calibrate_estimator_installs_only_on_request():
    src = _src("scripts/calibrate_estimator.py")
    calls = [m.start() for m in re.finditer(r"^\s+install\(sk, ", src, flags=re.M)]
    assert len(calls) == 1, "expected exactly one install() call site"
    guard = src.rfind("if args.install:", 0, calls[0])
    assert guard != -1 and calls[0] - guard < 60, "install() must sit directly under `if args.install:`"
    assert '"--install", action="store_true"' in src


def test_calibrate_never_writes_config():
    src = _src("scripts/calibrate.py")
    assert "default.yaml\").write" not in src and "safe_dump" not in src


def test_calibrate_jobs_cover_every_seed_once():
    from scripts import calibrate

    cfg = yaml.safe_load((REPO / "configs" / "default.yaml").read_text())
    jobs = calibrate.make_jobs(cfg, None, [0, 1, 2, 3, 4], quick=False, red_s=90, green_s=45)
    per_seed = 2 + len(calibrate.C2_GRID)
    assert len(jobs) == 5 * per_seed
    keys = {(j["kind"], j.get("scheme"), j.get("tw_share"), j["seed"]) for j in jobs}
    assert len(keys) == len(jobs), "duplicate (run, seed) job"
    assert {j["seed"] for j in jobs} == {0, 1, 2, 3, 4}
    assert all(j["red_s"] == 90 and j["green_s"] == 45 and j["cycles"] == 3 for j in jobs)
    only_c2 = calibrate.make_jobs(cfg, "c2", [7], quick=True, red_s=90, green_s=45)
    assert [j["tw_share"] for j in only_c2] == calibrate.C2_GRID_QUICK


def test_calibrate_c2_aggregates_seed_means():
    from scripts import calibrate

    def res(seed, tw, veh):
        return {"kind": "c2", "seed": seed, "tw_share": tw,
                "out": {"discharge": {"veh_per_s": veh, "hcm_pcu_per_s": 2.0, "area_units_per_s": 1.0 + tw},
                        "n_discharged": 10, "sat_frac": 1.0, "queue_emptied": False}}

    raw = [res(0, 0.0, 1.0), res(0, 0.5, 3.0), res(1, 0.0, 2.0), res(1, 0.5, 4.0)]
    out = calibrate.run_c2(raw)
    assert out["seeds"] == [0, 1]
    assert [r["veh_per_s"] for r in out["rows"]] == [1.5, 3.5]
    assert out["summary"]["hcm_pcu_per_s"]["cv_pct"] == 0.0
    assert out["a5_supported"] and all(out["a5_supported_per_seed"].values())
