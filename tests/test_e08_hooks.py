"""E8 sensitivity hooks: the config-driven two-wheeler perturbation and the per-class
time-loss sums that let PWD be recomputed at another occupancy vector."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import metrics  # noqa: E402
from src.config import load_config  # noqa: E402
from src.hap import Fleet  # noqa: E402


def _cfg() -> dict:
    return load_config(str(ROOT / "configs" / "default.yaml"))


def test_default_perturbation_is_nominal():
    cfg = _cfg()
    assert cfg["fleet"]["equivalency_perturbation"] == 0.0
    nominal = Fleet.from_config(cfg)
    explicit = Fleet(nominal.classes.values(), weight_scheme=nominal.weight_scheme,
                     a_bar_calibrated=cfg["fleet"]["a_bar_calibrated"]["hcm"])
    assert nominal.rho == explicit.rho
    assert nominal.a_bar == explicit.a_bar


def test_perturbation_moves_only_the_two_wheeler_weight():
    cfg = _cfg()
    base = Fleet.from_config(cfg).rho
    for d in (-0.2, 0.2):
        c = copy.deepcopy(cfg)
        c["fleet"]["equivalency_perturbation"] = d
        rho = Fleet.from_config(c).rho
        for n, v in base.items():
            expect = v * (1 + d) if n.startswith("two") else v
            assert np.isclose(rho[n], expect), (n, rho[n], expect)


def test_tl_sums_reproduce_pwd():
    cfg = _cfg()
    fleet = Fleet.from_config(cfg)
    rng = np.random.default_rng(0)
    trips = [{"travel_time": 100 + 50 * rng.random(), "waiting": 20 * rng.random(),
              "timeloss": 40 * rng.random(), "vclass": rng.choice(fleet.names)} for _ in range(200)]
    m = metrics.compute(trips, [{"a": 1.0}], fleet, cfg, 0.0)
    occ = fleet.occupancy
    num = sum(occ[c] * m[f"tl_sum_{c}"] for c in fleet.names)
    den = sum(occ[c] * m[f"n_trips_{c}"] for c in fleet.names)
    assert np.isclose(num / den, m["pwd"])
