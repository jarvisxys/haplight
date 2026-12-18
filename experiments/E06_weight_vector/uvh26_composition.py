"""
E6 part 1, real-composition counterpart of C1 (prereg_DRAFT.md). Descriptive; no simulation.

Reads the UVH-26 validation ground truth (COCO JSON, consensus labels MV), maps classes to the
study classes with the fixed mapping of vision/uvh26_kernel.py ("Others" dropped), and per
frame computes the area estimator's ratio x_hat / x for that frame's class mix,
    r = a_bar_for(p_frame) / a_bar_for(p_all)
(Lemma 1 / Remark 2: the ratio for a queue of composition p is a_bar_for(p) / a_bar; the
estimator is calibrated to the pooled composition, as calibrate.py's C1 calibrates to the
realised one). Per weight scheme: pooled class shares, eps_real = max(|1 - P1(r)|,
|P99(r) - 1|) over frames with at least MIN_VEHICLES mapped vehicles, and the same at the
P5/P95 level, with a percentile bootstrap over frames. A frame is a snapshot of vehicles in
view, not a standing queue: the result is a proxy, reported as such.

  uv run python experiments/E06_weight_vector/uvh26_composition.py <UVH-26-MV-Val.json> --out <dir>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from src.config import load_config  # noqa: E402
from src.hap import Fleet  # noqa: E402
from vision.uvh26_kernel import STUDY_CLASSES, category_map  # noqa: E402

MIN_VEHICLES = 5
N_BOOT = 2000


def frame_counts(gt: dict) -> np.ndarray:
    """(n_frames, n_classes) mapped vehicle counts per frame."""
    cmap = category_map(gt["categories"])
    idx = {im["id"]: k for k, im in enumerate(gt["images"])}
    n = np.zeros((len(idx), len(STUDY_CLASSES)))
    for a in gt["annotations"]:
        c = cmap[a["category_id"]]
        if c >= 0:
            n[idx[a["image_id"]], c] += 1
    return n


def ratios(fleet: Fleet, counts: np.ndarray) -> np.ndarray:
    pooled = dict(zip(STUDY_CLASSES, counts.sum(axis=0)))
    a_ref = fleet.a_bar_for(pooled)
    return np.array([fleet.a_bar_for(dict(zip(STUDY_CLASSES, row))) / a_ref for row in counts])


def eps(r: np.ndarray, lo_q: float, hi_q: float) -> float:
    lo, hi = np.quantile(r, [lo_q, hi_q])
    return float(max(abs(1 - lo), abs(hi - 1)))


def summarise(r: np.ndarray, rng: np.random.Generator) -> dict:
    out = {"n_frames": int(r.size)}
    for name, (lo_q, hi_q) in {"p1_p99": (0.01, 0.99), "p5_p95": (0.05, 0.95)}.items():
        boots = np.array([eps(r[rng.integers(0, r.size, r.size)], lo_q, hi_q) for _ in range(N_BOOT)])
        out[f"eps_{name}"] = eps(r, lo_q, hi_q)
        out[f"eps_{name}_ci"] = [float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975))]
    out["ratio_quantiles"] = {str(q): float(np.quantile(r, q)) for q in (0.01, 0.05, 0.5, 0.95, 0.99)}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gt", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    cfg = load_config(str(ROOT / "configs" / "default.yaml"))
    counts = frame_counts(json.loads(args.gt.read_text(encoding="utf-8")))
    keep = counts.sum(axis=1) >= MIN_VEHICLES
    tot = counts.sum(axis=0)
    res = {"source": args.gt.name, "min_vehicles": MIN_VEHICLES, "n_frames_all": int(counts.shape[0]),
           "shares": dict(zip(STUDY_CLASSES, (tot / tot.sum()).round(4).tolist())),
           "simulated_fleet_shares": {n: c.share for n, c in Fleet.from_config(cfg).classes.items()}}
    rng = np.random.default_rng(0)
    for scheme in ("hcm", "area"):
        fleet = Fleet.from_config(cfg, weight_scheme=scheme)
        res[scheme] = {"epsilon_star": fleet.epsilon_star, **summarise(ratios(fleet, counts[keep]), rng)}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "uvh26_composition.json").write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
