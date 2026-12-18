"""
E9 analysis (prereg_DRAFT.md; H7, generalisation). Runs no episodes.

Input: a runs root holding E01/, E04/ and E09/ as pulled, and E9's manifest.json
(make_jobs.py; paths in it are relative to the root).

Part A, zero-shot transfer to S3. Per source (S1, S2) and eta, over (E1 training seed,
test seed) pairs; GreedyHAP, MaxPressure and the in-domain S3 policy come from E1's S3
evaluation file of the same training seed:
  check    the classical columns re-run in the source's seed-0 job must equal E1's exactly
           (same pipeline); otherwise the analysis stops.
  H7       d = ATT(GreedyHAP) - ATT(zero-shot). Failed episode (deadlock, or throughput
           below 95 % of MaxPressure's on the same seed; E1's rule) takes the worst rank;
           both failed: dropped. One-sided Wilcoxon (zero-shot better), Holm over the two
           sources within each eta; supported if Holm p < alpha and the median relative
           improvement d / ATT(GreedyHAP) is positive. Median relative improvement with E1's
           hierarchical BCa interval (training seeds, then test seeds).
  F        retained fraction (G - Z) / (G - I), G, Z, I the median ATT of GreedyHAP,
           zero-shot and in-domain over the pairs where none of the three failed;
           hierarchical percentile bootstrap. Reported only where the in-domain gain G - I
           has a 95 % interval above 0, otherwise NaN with defined = False.
  arms     median ATT and AQL, deadlock and unserved-demand counts with Wilson intervals.
Part B, unseen demand (E4 episodes, eta 0.6): per (scenario, cell), d = ATT(GreedyHAP) -
  ATT(HAPLight-RL) over the paired seeds, the same worst-rank rule, one-sided Wilcoxon, Holm
  over the 9 cells; the bootstrap groups are the E1 training seeds (E4 seed k uses
  checkpoint k mod 5). Retains its sign of advantage where Holm p < alpha.

  uv run python experiments/E09_generalisation/analysis.py <runs root> [--manifest m] [--out dir]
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

RL, GREEDY, ANCHOR = "HAPLight-RL", "GreedyHAP", "MaxPressure"
N_CKPT_E4 = 5                                      # E4: seed k uses E1 checkpoint k mod 5


def _a(d: dict, key: str) -> np.ndarray:
    return np.asarray(d[key], float)


def failed(m: dict, anchor: dict) -> np.ndarray:
    return (_a(m, "deadlock") > 0) | (_a(m, "tp") < E1.MIN_TP_FRACTION * _a(anchor, "tp"))


def signed(g: np.ndarray, z: np.ndarray, fg: np.ndarray, fz: np.ndarray):
    """d = g - z and rel = d / g with E1's worst-rank rule; both-failed pairs dropped."""
    d = g - z
    rel = np.divide(d, g, out=np.full_like(d, np.nan), where=g != 0)
    d = np.where(fz & ~fg, -np.inf, np.where(fg & ~fz, np.inf, d))
    rel = np.where(fz & ~fg, -np.inf, np.where(fg & ~fz, np.inf, rel))
    keep = ~(fg & fz)
    return d[keep], rel[keep]


def wilcoxon_greater(d: np.ndarray) -> float:
    dw = E1.worst_rank_values(d)
    nz = dw[dw != 0]
    return float(stats.wilcoxon(nz, alternative="greater").pvalue) if nz.size else 1.0


def check_classical(zs: dict, e1: dict, names: list, etas: list) -> None:
    for eta in etas:
        for n in names:
            if n not in zs["raw"][eta]:
                raise ValueError(f"check column {n} missing from the zero-shot seed-0 file")
            for k in ("att", "tp", "deadlock"):
                a, b = _a(zs["raw"][eta][n], k), _a(e1["raw"][eta][n], k)
                if a.shape != b.shape or not np.allclose(a, b, rtol=1e-9, atol=1e-9):
                    raise ValueError(f"{n} {k} at eta {eta} differs from E1's S3 file: not the same pipeline")


def retained(groups: list, n_boot: int, rng: np.random.Generator, alpha: float) -> dict:
    """groups: per training seed, (G, Z, I) ATT arrays over the pairs where none failed."""
    groups = [g for g in groups if g[0].size]
    if not groups:
        return {"F": float("nan"), "F_lo": float("nan"), "F_hi": float("nan"), "gain_in": float("nan"),
                "gain_in_lo": float("nan"), "gain_in_hi": float("nan"), "defined": False}

    def stat(gs):
        G, Z, I = (np.median(np.concatenate([g[j] for g in gs])) for j in range(3))
        return G - I, (G - Z) / (G - I) if G != I else np.nan

    gain, F = stat(groups)
    gb, fb = np.empty(n_boot), np.empty(n_boot)
    for b in range(n_boot):
        pick = rng.integers(0, len(groups), len(groups))
        gs = []
        for i in pick:
            g = groups[i]
            t = rng.integers(0, g[0].size, g[0].size)
            gs.append(tuple(x[t] for x in g))
        gb[b], fb[b] = stat(gs)
    q = [100 * alpha / 2, 100 * (1 - alpha / 2)]
    g_lo, g_hi = np.percentile(gb, q)
    defined = bool(g_lo > 0)
    f_lo, f_hi = np.nanpercentile(fb, q) if defined else (np.nan, np.nan)
    return {"F": float(F) if defined else float("nan"), "F_lo": float(f_lo), "F_hi": float(f_hi),
            "gain_in": float(gain), "gain_in_lo": float(g_lo), "gain_in_hi": float(g_hi), "defined": defined}


def part_a(root: Path, man: dict, cfg: dict, rng: np.random.Generator) -> dict:
    alpha = float(cfg["evaluation"]["alpha"])
    n_boot = int(cfg["evaluation"]["bootstrap_resamples"])
    read = lambda rel: json.loads((root / rel).read_text(encoding="utf-8"))  # noqa: E731
    seeds = [str(s) for s in man["train_seeds"]]
    e1 = {s: read(man["e1_target"][s]) for s in seeds}
    tests, ret, arms = [], [], []
    for eta in man["etas"]:
        fam = []
        for src, files in man["zero_shot"].items():
            zs = {s: read(files[s]) for s in seeds if s in files}
            check_classical(zs[seeds[0]], e1[seeds[0]], man["check_classical"], man["etas"])
            ds, rels, fgroups = [], [], []
            per_arm = {"zero-shot": [], GREEDY: [], "in-domain": []}
            for s, z in zs.items():
                r1, rz = e1[s]["raw"][eta], z["raw"][eta][RL]
                g, i, a = r1[GREEDY], r1[RL], r1[ANCHOR]
                fg, fz, fi = failed(g, a), failed(rz, a), failed(i, a)
                d, rel = signed(_a(g, "att"), _a(rz, "att"), fg, fz)
                ds.append(d)
                rels.append(rel)
                ok = ~(fg | fz | fi)
                fgroups.append((_a(g, "att")[ok], _a(rz, "att")[ok], _a(i, "att")[ok]))
                for arm, m in (("zero-shot", rz), (GREEDY, g), ("in-domain", i)):
                    per_arm[arm].append(m)
            d = np.concatenate(ds)
            med, lo, hi = E1.bca_median(rels, n_boot, rng)
            fam.append({"source": src, "eta": float(eta), "n_pairs": int(d.size),
                        "n_worst_rank_zero_shot": int(np.isneginf(d).sum()),
                        "n_worst_rank_greedy": int(np.isposinf(d).sum()), "p": wilcoxon_greater(d),
                        "rank_biserial": E1.rank_biserial(E1.worst_rank_values(d)),
                        "median_rel": med, "ci_lo": lo, "ci_hi": hi})
            ret.append({"source": src, "eta": float(eta), **retained(fgroups, n_boot, rng, alpha)})
            for arm, ms in per_arm.items():
                row = {"source": src, "eta": float(eta), "arm": arm}
                for k in ("att", "aql"):
                    row[f"median_{k}"] = float(np.median(np.concatenate([_a(m, k) for m in ms])))
                for k in ("deadlock", "unserved_demand"):
                    flag = np.concatenate([_a(m, k) > 0 for m in ms])
                    row[f"{k}_k"], row[f"{k}_n"] = int(flag.sum()), int(flag.size)
                    row[f"{k}_lo"], row[f"{k}_hi"] = E1.wilson(int(flag.sum()), int(flag.size))
                arms.append(row)
        for row, p in zip(fam, E1.holm([r["p"] for r in fam])):
            row["p_holm"] = p
            row["primary"] = row["eta"] == 0.6
            row["supported"] = bool(p < alpha and row["median_rel"] > 0)
        tests.extend(fam)
    return {"a_tests": pd.DataFrame(tests), "a_retained": pd.DataFrame(ret), "a_arms": pd.DataFrame(arms)}


def part_b(root: Path, man: dict, cfg: dict, rng: np.random.Generator) -> pd.DataFrame:
    alpha = float(cfg["evaluation"]["alpha"])
    n_boot = int(cfg["evaluation"]["bootstrap_resamples"])
    ep = pd.concat([pd.read_csv(root / rel) for rel in man["e4"].values()], ignore_index=True)
    rows = []
    for (sc, cell), x in ep.groupby(["scenario", "condition"], sort=True):
        w = {n: x[x.driver == n].set_index("seed").sort_index() for n in (RL, GREEDY, ANCHOR)}
        seeds = w[RL].index.intersection(w[GREEDY].index).intersection(w[ANCHOR].index)
        cols = {n: {k: w[n].loc[seeds, k].to_numpy(float) for k in ("att", "tp", "deadlock")} for n in w}
        fg, fz = failed(cols[GREEDY], cols[ANCHOR]), failed(cols[RL], cols[ANCHOR])
        grp = np.asarray(seeds) % N_CKPT_E4
        keep = ~(fg & fz)
        d, rel = signed(cols[GREEDY]["att"], cols[RL]["att"], fg, fz)
        rel_groups = [rel[grp[keep] == k] for k in range(N_CKPT_E4)]
        med, lo, hi = E1.bca_median(rel_groups, n_boot, rng)
        rows.append({"scenario": sc, "cell": cell, "n_pairs": int(d.size),
                     "n_worst_rank_rl": int(np.isneginf(d).sum()), "n_worst_rank_greedy": int(np.isposinf(d).sum()),
                     "p": wilcoxon_greater(d), "rank_biserial": E1.rank_biserial(E1.worst_rank_values(d)),
                     "median_rel": med, "ci_lo": lo, "ci_hi": hi})
    for row, p in zip(rows, E1.holm([r["p"] for r in rows])):
        row["p_holm"] = p
        row["retains_sign"] = bool(p < alpha)
    return pd.DataFrame(rows)


def analyse(root: Path, man: dict, cfg: dict, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    out = part_a(root, man, cfg, rng)
    out["b_tests"] = part_b(root, man, cfg, rng)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--manifest", type=Path, default=HERE / "manifest.json")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    man = json.loads(args.manifest.read_text(encoding="utf-8"))
    cfg = load_config(str(ROOT / "configs" / "default.yaml"))
    res = analyse(args.root, man, cfg)
    out = args.out or args.root / "E09" / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    for k, df in res.items():
        df.to_csv(out / f"e09_{k}.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        for k in ("a_tests", "a_retained", "b_tests"):
            print(res[k].to_string(index=False))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
