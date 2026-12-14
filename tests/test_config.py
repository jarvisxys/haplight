"""Config overlays (src/config.py): experiments change numbers only through
committed YAML overlays deep-merged over configs/default.yaml."""
import sys
from pathlib import Path

import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.config import deep_merge, load_config, provenance

ROOT = Path(__file__).resolve().parents[1]
CFG = ROOT / "configs" / "default.yaml"


def test_deep_merge_nested_and_does_not_mutate():
    base = {"a": {"b": 1, "c": 2}, "d": [1, 2]}
    out = deep_merge(base, {"a": {"c": 5}, "d": [3]})
    assert out == {"a": {"b": 1, "c": 5}, "d": [3]}
    assert base == {"a": {"b": 1, "c": 2}, "d": [1, 2]}


def test_unknown_overlay_key_is_an_error():
    with pytest.raises(KeyError):
        deep_merge({"rl": {"cas": {"C": 0}}}, {"rl": {"cass": {"C": 1}}})


def test_experiment_overlays_load(tmp_path):
    """Every committed overlay under experiments/ applies cleanly to the default config."""
    base = yaml.safe_load(CFG.read_text())
    overlays = sorted((ROOT / "experiments").glob("*/*.yaml"))
    for ov in overlays:
        cfg = load_config(CFG, [ov])
        assert set(cfg) == set(base)
    p = tmp_path / "ov.yaml"
    p.write_text("rl:\n  cas:\n    C: 7.5\n")
    cfg = load_config(CFG, [p])
    assert cfg["rl"]["cas"]["C"] == 7.5
    assert cfg["rl"]["cas"]["gamma"] == base["rl"]["cas"]["gamma"]
    prov = provenance(CFG, [p])
    assert prov["overlays"][0]["path"] == str(p) and len(prov["config_sha256"]) == 64
