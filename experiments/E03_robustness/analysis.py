"""
E3 analysis (prereg.md; H3, sensing robustness).

Input: the pulled E3 run root and manifest.json (written by make_jobs.py). Per scenario and
sensing kernel: one evaluate_policy output for the classical methods, one per E1 training
seed for HAPLight-RL (and the learned baselines on the first training seeds), and FixedTime
once at eta 0. eta = 0 of the measured kernels is the synthetic file's eta = 0 (same
condition).

Per method m, (training seed, test seed) pair and kernel: r_m(eta) = M(eta) / M(0), with M
the chosen metric (--metric; the prereg fixes it after the D08 pilot). Then:
  slope    OLS slope of r_m on eta over the kernel's grid, per pair; the method's slope is
           the mean over pairs.
  H3       Delta = slope(HAPLight-RL) - slope(c) for c in {GreedyHAP, MaxPressure, CABP}.
           Crossed bootstrap (evaluation.bootstrap_resamples): training seeds of each method
           and the test seeds are resampled independently; the test-seed draw is shared by
           the two methods, so the comparison stays paired on demand. One-sided p =
           (1 + #{Delta_b >= 0}) / (B + 1); Holm over the three comparators within each
           (scenario, kernel). Synthetic and rtdetr are the primary families, yolo secondary.
           GreedyHAP-SA and the learned baselines: same statistic, reported outside Holm.
  OOD      the same comparison on r(1.0), and on the slope over eta in {0.6, 0.8, 1.0}.
  kernels  per method, slope(kernel) - slope(synthetic) with a bootstrap CI (descriptive).
  levels   median M(eta) per method, kernel and eta (absolute level beside the curve).
  failures deadlock, unserved-demand and stranded episodes per (method, kernel, eta),
           Wilson 95 % CI; vehicles still waiting to enter (sum of unserved_end) beside
           completed trips. Stranded (D08 rule): unserved_end > 0 where the same pair at
           eta 0 had 0, or TP < 0.95 TP(eta 0). Any stranded or deadlocked cell puts the
           att_ins sensitivity in the main text (prereg).

  uv run python experiments/E03_robustness/analysis.py <run root> --metric att_ins [--out <dir>]
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from src.config import load_config  # noqa: E402

RL = "HAPLight-RL"
PRIMARY = ["GreedyHAP", "MaxPressure", "CABP"]
PRIMARY_KERNELS = ["synthetic", "rtdetr"]
OOD_ETAS = [0.6, 0.8, 1.0]
MIN_TP_FRACTION = 0.95           # stranded rule (pilot_metric.md, prereg)


def holm(p: list) -> list:
    p = np.asarray(p, float)
    order = np.argsort(p)
    adj = np.empty_like(p)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(p) - rank) * p[i]))
        adj[i] = running
    return adj.tolist()


def wilson(k: int, n: int, z: float = 1.959963984540054):
    if n == 0:
        return float("nan"), float("nan")
    ph = k / n
    den = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / den
    h = z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


def _key(eta: float) -> str:
    return str(float(eta))


def load_curves(root: Path, man: dict, sc: str, kernel: str, metric: str) -> dict:
    """name -> {"etas": [...], metric: array (n_train, n_eta, n_test), plus deadlock,
    unserved_demand, unserved_end and tp arrays of the same shape}. eta 0 is prepended
    from the synthetic files for the measured kernels."""
    m = man["scenarios"][sc]
    syn, ker = m["kernels"]["synthetic"], m["kernels"][kernel]
    etas = [0.0] + [e for e in ker["etas"] if e != 0.0]
    fields = [metric, "deadlock", "unserved_demand", "unserved_end", "tp"]

    def read(rel: str) -> dict:
        return json.loads((root / rel).read_text(encoding="utf-8"))

    def stack(files_k: list, files_0: list, name: str) -> dict:
        out = {}
        for f in fields:
            per_seed = []
            for fk, f0 in zip(files_k, files_0):
                rows = [f0["raw"][_key(0.0)][name][f]] + [fk["raw"][_key(e)][name][f] for e in etas[1:]]
                per_seed.append(rows)
            out[f] = np.asarray(per_seed, float)
        out["etas"] = etas
        return out

    curves = {}
    cl_k, cl_0 = read(ker["classical"]), read(syn["classical"])
    for name in man["classical"]:
        curves[name] = stack([cl_k], [cl_0], name)
    seeds = list(ker["policy"])
    pol_k = {s: read(ker["policy"][s]) for s in seeds}
    pol_0 = {s: read(syn["policy"][s]) for s in seeds}
    curves[RL] = stack([pol_k[s] for s in seeds], [pol_0[s] for s in seeds], RL)
    for name in m["learned"]:
        have = [s for s in seeds if name in pol_k[s]["raw"][_key(etas[-1])]]
        if have:
            curves[name] = stack([pol_k[s] for s in have], [pol_0[s] for s in have], name)
    return curves


def stranded(c: dict, j: int) -> np.ndarray:
    """D08 rule at grid index j against eta 0 (index 0), per (training seed, test seed)."""
    ue, tp = c["unserved_end"], c["tp"]
    return ((ue[:, j, :] > 0) & (ue[:, 0, :] == 0)) | (tp[:, j, :] < MIN_TP_FRACTION * tp[:, 0, :])


def relative(a: np.ndarray) -> np.ndarray:
    return a / a[:, :1, :]


def slopes(r: np.ndarray, etas: list, subset: list | None = None) -> np.ndarray:
    """OLS slope of r on eta per (training seed, test seed): array (n_train, n_test)."""
    idx = [etas.index(e) for e in (subset or etas)]
    x = np.asarray([etas[i] for i in idx], float)
    y = r[:, idx, :]
    xc = x - x.mean()
    return np.einsum("j,ijk->ik", xc, y - y.mean(axis=1, keepdims=True)) / (xc @ xc)


def crossed_boot(a: np.ndarray, b: np.ndarray, n_boot: int, rng: np.random.Generator) -> np.ndarray:
    """Bootstrap of mean(a) - mean(b); a, b are (n_train, n_test) with the same test seeds.
    Training seeds of each method and the test seeds are drawn independently; the test-seed
    draw is shared."""
    n_test = a.shape[1]
    out = np.empty(n_boot)
    for i in range(n_boot):
        t = rng.integers(0, n_test, n_test)
        ia = rng.integers(0, a.shape[0], a.shape[0])
        ib = rng.integers(0, b.shape[0], b.shape[0])
        out[i] = a[np.ix_(ia, t)].mean() - b[np.ix_(ib, t)].mean()
    return out


def compare(a: np.ndarray, b: np.ndarray, n_boot: int, rng: np.random.Generator) -> dict:
    boot = crossed_boot(a, b, n_boot, rng)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"delta": float(a.mean() - b.mean()), "ci_lo": float(lo), "ci_hi": float(hi),
            "p_one_sided": float((1 + np.sum(boot >= 0)) / (n_boot + 1))}


def analyse(root: Path, man: dict, cfg: dict, metric: str, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    n_boot = int(cfg["evaluation"]["bootstrap_resamples"])
    alpha = float(cfg["evaluation"]["alpha"])
    rows = {k: [] for k in ("slopes", "tests", "ood", "kernels", "levels", "failures")}
    base_slopes = {}
    for sc in man["scenarios"]:
        for kernel in man["scenarios"][sc]["kernels"]:
            curves = load_curves(root, man, sc, kernel, metric)
            etas = curves[RL]["etas"]
            rel = {n: relative(c[metric]) for n, c in curves.items()}
            sl = {n: slopes(r, etas) for n, r in rel.items()}
            for n, s in sl.items():
                rows["slopes"].append({"scenario": sc, "kernel": kernel, "method": n,
                                       "slope": float(s.mean()), "n_train": s.shape[0]})
                for j, e in enumerate(etas):
                    rows["levels"].append({"scenario": sc, "kernel": kernel, "method": n, "eta": e,
                                           "median": float(np.median(curves[n][metric][:, j, :])),
                                           "median_relative": float(np.median(rel[n][:, j, :]))})
                    c = curves[n]
                    nn = c["deadlock"][:, j, :].size
                    flags = {"deadlock": c["deadlock"][:, j, :] > 0,
                             "unserved_demand": c["unserved_demand"][:, j, :] > 0,
                             "stranded": stranded(c, j)}
                    for what, flag in flags.items():
                        k = int(flag.sum())
                        lo, hi = wilson(k, nn)
                        rows["failures"].append({"scenario": sc, "kernel": kernel, "method": n, "eta": e,
                                                 "outcome": what, "k": k, "n": nn, "ci_lo": lo, "ci_hi": hi,
                                                 "unserved_vehicles": float(c["unserved_end"][:, j, :].sum())})
            fam = []
            for c in curves:
                if c == RL:
                    continue
                res = compare(sl[RL], sl[c], n_boot, rng)
                in_family = c in PRIMARY
                fam.append(dict(scenario=sc, kernel=kernel, comparator=c, in_family=in_family,
                                family_role=("primary" if kernel in PRIMARY_KERNELS else "secondary")
                                if in_family else "reported", **res))
                r1 = compare(rel[RL][:, etas.index(1.0), :], rel[c][:, etas.index(1.0), :], n_boot, rng)
                so = compare(slopes(rel[RL], etas, OOD_ETAS), slopes(rel[c], etas, OOD_ETAS), n_boot, rng)
                rows["ood"].append({"scenario": sc, "kernel": kernel, "comparator": c,
                                    **{f"r1_{k}": v for k, v in r1.items()},
                                    **{f"slope_hi_{k}": v for k, v in so.items()}})
            fam_in = [f for f in fam if f["in_family"]]
            for f, p in zip(fam_in, holm([f["p_one_sided"] for f in fam_in])):
                f["p_holm"] = p
                f["h3_holds"] = bool(p < alpha)
            rows["tests"].extend(fam)
            if kernel == "synthetic":
                base_slopes[sc] = sl
            else:
                for n, s in sl.items():
                    if n in base_slopes[sc]:
                        b = base_slopes[sc][n]
                        # Same models, same test seeds: bootstrap the paired difference.
                        res = compare(s - b, np.zeros_like(s), n_boot, rng) if b.shape == s.shape else {}
                        rows["kernels"].append({"scenario": sc, "kernel": kernel, "method": n,
                                                "slope_minus_synthetic": float(s.mean() - b.mean()),
                                                **{k: v for k, v in res.items() if k != "delta"}})
    return {k: pd.DataFrame(v) for k, v in rows.items()}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--manifest", type=Path, default=None, help="default: <root>/manifest.json")
    ap.add_argument("--metric", required=True, choices=["att", "att_ins"])
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    man = json.loads((args.manifest or args.root / "manifest.json").read_text(encoding="utf-8"))
    cfg = load_config(str(ROOT / "configs" / "default.yaml"))
    res = analyse(args.root, man, cfg, args.metric)
    out = args.out or args.root / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    for k, df in res.items():
        df.to_csv(out / f"e03_{k}_{args.metric}.csv", index=False)   # att and att_ins side by side
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(res["slopes"].to_string(index=False))
        print(res["tests"].to_string(index=False))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
