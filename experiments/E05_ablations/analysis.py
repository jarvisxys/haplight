"""
E5 ablation analysis (prereg_DRAFT.md).

Input: a root holding E1's pulled S2 run folder (E01/...) and this experiment's (E05A/...),
and manifest.json from make_jobs.py. Per variant v, eta in {0, 0.6} and metric in {att, aql},
over (training seed, test seed) pairs, the full method being E1's HAPLight-RL on the same
training seed:
  d = M(v) - M(full) (positive: removing the component made things worse), rel = d / M(full);
  a failed episode (deadlock, or throughput below 95 % of MaxPressure's on the same seed;
  E1's rule) takes the worst rank against the method that failed, both failed = tie, dropped;
  two-sided Wilcoxon signed-rank on the worst-rank values, Holm over the variants within
  each (eta, metric); median rel with E1's hierarchical BCa interval (training seeds, then
  test seeds); failure counts per arm.

  uv run python experiments/E05_ablations/analysis.py <root> [--out <dir>]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from src.config import load_config  # noqa: E402

_spec = importlib.util.spec_from_file_location("e01_analysis", ROOT / "experiments/E01_main_comparison/analysis.py")
E1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(E1)

OURS = "HAPLight-RL"
METRICS = ("att", "aql")


def pairs_for(full: dict, var: dict, eta: str, metric: str) -> tuple[list, list, dict]:
    """Per training seed: (d, rel) with failures as +-inf; plus failure counts."""
    ds, rels, counts = [], [], {"full_failed": 0, "variant_failed": 0, "n": 0}
    for seed in full:
        fr, vr = full[seed]["raw"][eta], var[seed]["raw"][eta]
        raw = {OURS: fr[OURS], "variant": vr[OURS], "MaxPressure": fr["MaxPressure"]}
        f_full, f_var = E1.failed_flags(raw, OURS), E1.failed_flags(raw, "variant")
        a, b = np.asarray(raw[OURS][metric], float), np.asarray(raw["variant"][metric], float)
        d = b - a
        rel = np.divide(d, a, out=np.full_like(d, np.nan), where=a != 0)
        d = np.where(f_var & ~f_full, np.inf, np.where(f_full & ~f_var, -np.inf, d))
        rel = np.where(f_var & ~f_full, np.inf, np.where(f_full & ~f_var, -np.inf, rel))
        keep = ~(f_full & f_var)
        ds.append(d[keep])
        rels.append(rel[keep])
        counts["full_failed"] += int(f_full.sum())
        counts["variant_failed"] += int(f_var.sum())
        counts["n"] += int(f_full.size)
    return ds, rels, counts


def analyse(full: dict, variants: dict, etas: list, cfg: dict, rng: np.random.Generator) -> pd.DataFrame:
    n_boot = int(cfg["evaluation"]["bootstrap_resamples"])
    alpha = float(cfg["evaluation"]["alpha"])
    rows = []
    for eta in etas:
        for metric in METRICS:
            fam = []
            for v, files in variants.items():
                ds, rels, counts = pairs_for(full, files, eta, metric)
                d = np.concatenate(ds)
                w = E1.worst_rank_values(d)
                nz = w[w != 0]
                p = float(stats.wilcoxon(nz, alternative="two-sided").pvalue) if nz.size else 1.0
                med, lo, hi = E1.bca_median(rels, n_boot, rng, alpha=alpha)
                fam.append(dict(eta=float(eta), metric=metric, variant=v, n_pairs=int(d.size),
                                median_rel=med, ci_lo=lo, ci_hi=hi, rank_biserial=E1.rank_biserial(w),
                                p=p, **counts))
            for f, ph in zip(fam, E1.holm([f["p"] for f in fam])):
                f["p_holm"] = ph
                f["significant"] = bool(ph < alpha)
            rows.extend(fam)
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--manifest", type=Path, default=HERE / "manifest.json")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    man = json.loads(args.manifest.read_text(encoding="utf-8"))
    cfg = load_config(str(ROOT / "configs" / "default.yaml"))

    def read(rel: str) -> dict:
        ev = json.loads((args.root / rel).read_text(encoding="utf-8"))
        if ev["seeds"] != man["test_seeds"]:
            raise ValueError(f"{rel}: test seeds differ from the manifest")
        return ev

    full = {s: read(r) for s, r in man["full"].items()}
    variants = {v: {s: read(r) for s, r in files.items()} for v, files in man["variants"].items()}
    df = analyse(full, variants, man["etas"], cfg, np.random.default_rng(20261218))
    out = args.out or args.root / "analysis_e05a"
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "e05a_ablations.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
