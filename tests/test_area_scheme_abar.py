"""E6 guard: the installed per-movement a_bar (fitted under HCM weights) is applied only
under the HCM scheme; under the area scheme the estimator uses the fleet's exact a_bar."""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.env import HAPLightEnv  # noqa: E402
from src.hap import Fleet  # noqa: E402


def test_per_movement_abar_only_under_hcm():
    cfg = yaml.safe_load((ROOT / "configs" / "default.yaml").read_text())
    net = str(ROOT / "nets" / "grid4x4")
    hcm = HAPLightEnv(net, cfg, Fleet.from_config(cfg, weight_scheme="hcm"), seed=0, eta=0.0, estimator="area")
    area_fleet = Fleet.from_config(cfg, weight_scheme="area")
    area = HAPLightEnv(net, cfg, area_fleet, seed=0, eta=0.0, estimator="area")
    assert len(hcm._a_bar_per_movement) > 0
    assert area._a_bar_per_movement == {}
    assert area_fleet.epsilon_star < 1e-12          # area weights: estimator exact with a_bar
