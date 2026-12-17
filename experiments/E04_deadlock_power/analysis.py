"""
E4 analysis (prereg_DRAFT.md; framing A, decision 0019; design 0021).

Input: the pulled E4 root with one folder per scenario holding deadlock_pilot.py's
episodes.csv. Optionally the E1 run root for the H6 cost side.

Per cell (scenario x condition) and method: n, deadlock count with a Wilson 95 % CI,
unserved demand, mean spillback share, storage-barrier engagement (theta 0.15), median ATT
and AQL. Pooled over cells: deadlock count with its Wilson upper bound, per method.
Paired comparisons on seed, per cell (framing A: reported, a cell with no discordant pair
is "no deadlock observed", not a failed test):
  H6: GreedyHAP-SA vs MaxPressure and vs GreedyHAP; H4 (stress): HAPLight-RL vs
  HAPLight-RL-unconstrained. One-sided exact McNemar (the first method deadlocks less),
  Holm over every H6 comparison; H4 its own family. Risk difference with a Newcombe
  (hybrid score) interval. Spillback: paired mean difference with a 95 % percentile
  bootstrap CI (descriptive, no test).
H6 cost side (with --e1): GreedyHAP-SA non-inferior to GreedyHAP on E1's nominal ATT at
eta 0.6, margin = MPE: one-sided Wilcoxon on GreedyHAP x (1 + MPE) - GreedyHAP-SA, per
scenario, over (training seed, test seed) pairs.

  uv run python experiments/E04_deadlock_power/analysis.py <E4 root> [--e1 <E1 root>] [--out <dir>]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from src.config import load_config  # noqa: E402

PAIRS_H6 = [("GreedyHAP-SA", "MaxPressure"), ("GreedyHAP-SA", "GreedyHAP")]
PAIRS_H4 = [("HAPLight-RL", "HAPLight-RL-unconstrained")]
Z = 1.959963984540054


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    den = 1 + Z * Z / n
    c = (p + Z * Z / (2 * n)) / den
    h = Z * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


def newcombe_paired(a: np.ndarray, b: np.ndarray) -> tuple[float, float, float]:
    """Risk difference p_a - p_b for paired binary outcomes, Newcombe (1998) method 10."""
    n = a.size
    p1, p2 = a.mean(), b.mean()
    l1, u1 = wilson(int(a.sum()), n)
    l2, u2 = wilson(int(b.sum()), n)
    d = p1 - p2
    n11, n10 = int((a & b).sum()), int((a & ~b).sum())
    n01, n00 = int((~a & b).sum()), int((~a & ~b).sum())
    den = math.sqrt((n11 + n10) * (n01 + n00) * (n11 + n01) * (n10 + n00))
    phi = (n11 * n00 - n10 * n01) / den if den > 0 else 0.0
    dl = math.sqrt(max(0.0, (p1 - l1) ** 2 - 2 * phi * (p1 - l1) * (u2 - p2) + (u2 - p2) ** 2))
    du = math.sqrt(max(0.0, (u1 - p1) ** 2 - 2 * phi * (u1 - p1) * (p2 - l2) + (p2 - l2) ** 2))
    return d, d - dl, d + du


def mcnemar_less(a: np.ndarray, b: np.ndarray) -> tuple[int, int, float]:
    """One-sided exact McNemar: method a deadlocks less often than b. Returns the
    discordant counts (a only, b only) and p = P(X <= a_only | a_only + b_only, 1/2)."""
    a_only, b_only = int((a & ~b).sum()), int((~a & b).sum())
    n = a_only + b_only
    p = float(stats.binom.cdf(a_only, n, 0.5)) if n else 1.0
    return a_only, b_only, p


def holm(p: list) -> list:
    p = np.asarray(p, float)
    adj, running = np.empty_like(p), 0.0
    for rank, i in enumerate(np.argsort(p)):
        running = max(running, min(1.0, (len(p) - rank) * p[i]))
        adj[i] = running
    return adj.tolist()


def load(root: Path) -> pd.DataFrame:
    frames = [pd.read_csv(f) for f in sorted(root.glob("*/episodes.csv"))]
    if not frames:
        raise FileNotFoundError(f"no */episodes.csv under {root}")
    return pd.concat(frames, ignore_index=True)


def per_cell(ep: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (sc, cond, drv), g in ep.groupby(["scenario", "condition", "driver"]):
        k, n = int(g["deadlock"].sum()), len(g)
        lo, hi = wilson(k, n)
        rows.append({"scenario": sc, "condition": cond, "method": drv, "n": n, "deadlock": k,
                     "deadlock_lo": lo, "deadlock_hi": hi, "unserved": int((g["unserved_demand"] > 0).sum()),
                     "spillback_mean": float(g["spillback_share"].mean()),
                     "barrier_engaged_mean": float(g["engaged_theta0.15"].mean()),
                     "att_median": float(g["att"].median()), "aql_median": float(g["aql"].median())})
    return pd.DataFrame(rows)


def pooled(ep: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for drv, g in ep.groupby("driver"):
        k, n = int(g["deadlock"].sum()), len(g)
        rows.append({"method": drv, "n": n, "deadlock": k, "wilson_hi": wilson(k, n)[1]})
    return pd.DataFrame(rows)


def comparisons(ep: pd.DataFrame, n_boot: int, rng: np.random.Generator) -> pd.DataFrame:
    rows = []
    for family, pairs in (("H6", PAIRS_H6), ("H4", PAIRS_H4)):
        fam = []
        for (sc, cond), g in ep.groupby(["scenario", "condition"]):
            wide = g.pivot(index="seed", columns="driver")
            for a, b in pairs:
                if a not in wide["deadlock"] or b not in wide["deadlock"]:
                    continue
                da, db = wide["deadlock"][a].to_numpy() > 0, wide["deadlock"][b].to_numpy() > 0
                a_only, b_only, p = mcnemar_less(da, db)
                rd, rlo, rhi = newcombe_paired(da, db)
                ds = (wide["spillback_share"][a] - wide["spillback_share"][b]).to_numpy(float)
                ds = ds[np.isfinite(ds)]
                boots = np.array([ds[rng.integers(0, ds.size, ds.size)].mean() for _ in range(n_boot)]) if ds.size else np.array([np.nan])
                fam.append({"family": family, "scenario": sc, "condition": cond, "method": a, "comparator": b,
                            "n": int(da.size), "a_only": a_only, "b_only": b_only, "p": p,
                            "risk_diff": rd, "rd_lo": rlo, "rd_hi": rhi,
                            "spill_diff": float(ds.mean()) if ds.size else float("nan"),
                            "spill_lo": float(np.quantile(boots, 0.025)), "spill_hi": float(np.quantile(boots, 0.975)),
                            "no_deadlock_observed": bool(not da.any() and not db.any())})
        for row, padj in zip(fam, holm([r["p"] for r in fam])):
            row["p_holm"] = padj
            rows.append(row)
    return pd.DataFrame(rows)


def h6_cost(e1_root: Path, mpe: float) -> pd.DataFrame:
    man = json.loads((e1_root / "manifest.json").read_text(encoding="utf-8"))
    rows = []
    for sc, spec in man["scenarios"].items():
        g, sa = [], []
        for rel in spec["evaluations"].values():
            raw = json.loads((e1_root / rel).read_text(encoding="utf-8"))["raw"]["0.6"]
            g.append(np.asarray(raw["GreedyHAP"]["att"], float))
            sa.append(np.asarray(raw["GreedyHAP-SA"]["att"], float))
        g, sa = np.concatenate(g), np.concatenate(sa)
        d = g * (1 + mpe) - sa
        nz = d[d != 0]
        p = float(stats.wilcoxon(nz, alternative="greater").pvalue) if nz.size else 1.0
        rows.append({"scenario": sc, "n_pairs": int(d.size), "median_rel_diff": float(np.median((sa - g) / g)),
                     "margin": mpe, "p_noninferior": p})
    return pd.DataFrame(rows)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--e1", type=Path, default=None)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    cfg = load_config(str(ROOT / "configs" / "default.yaml"))
    out = a.out or a.root / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    ep = load(a.root)
    cells, pool = per_cell(ep), pooled(ep)
    comp = comparisons(ep, int(cfg["evaluation"]["bootstrap_resamples"]), np.random.default_rng(20261217))
    cells.to_csv(out / "e04_cells.csv", index=False)
    pool.to_csv(out / "e04_pooled.csv", index=False)
    comp.to_csv(out / "e04_comparisons.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(pool.to_string(index=False))
        print(comp[["family", "scenario", "condition", "method", "comparator", "a_only", "b_only",
                    "p_holm", "spill_diff", "spill_lo", "spill_hi"]].to_string(index=False))
    if a.e1:
        cost = h6_cost(a.e1, float(cfg["evaluation"]["mpe_att_relative"]))
        cost.to_csv(out / "e04_h6_cost.csv", index=False)
        print(cost.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
