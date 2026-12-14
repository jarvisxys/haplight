"""
Config loading: configs/default.yaml plus optional experiment overlays.

An overlay is a YAML file holding only the keys an experiment changes (the
plan's experiments/EXX/*.yaml). Overlays are deep-merged in order, so numbers
still live only in committed YAML files, never on a command line, and every
run records which overlays it used and their hashes (`provenance`).
"""
from __future__ import annotations

import copy
import hashlib
from collections.abc import Mapping, Sequence
from pathlib import Path

import yaml


def deep_merge(base: Mapping, overlay: Mapping) -> dict:
    """Copy of `base` with `overlay` merged in; nested mappings merge, any
    other value replaces. A key that does not exist in `base` is an error, so
    a typo in an overlay cannot silently add an unused setting."""
    out = copy.deepcopy(dict(base))
    for key, value in overlay.items():
        if key not in out:
            raise KeyError(f"overlay key {key!r} does not exist in the base config")
        if isinstance(value, Mapping) and isinstance(out[key], Mapping):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def load_config(path: str | Path, overlays: Sequence[str | Path] = ()) -> dict:
    cfg = yaml.safe_load(Path(path).read_text())
    for ov in overlays:
        cfg = deep_merge(cfg, yaml.safe_load(Path(ov).read_text()) or {})
    return cfg


def provenance(path: str | Path, overlays: Sequence[str | Path] = ()) -> dict:
    """File names and SHA-256 of the base config and each overlay."""
    def sha(p: str | Path) -> str:
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()

    return {
        "config": str(path), "config_sha256": sha(path),
        "overlays": [{"path": str(o), "sha256": sha(o)} for o in overlays],
    }
