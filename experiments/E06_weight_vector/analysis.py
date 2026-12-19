"""
E6 analysis (prereg_DRAFT.md; H5, weight vector). Runs no episodes.

Input: a runs root holding E06/ as pulled, and E6's manifest.json (make_jobs.py).

Part 1, error budget, from scripts/calibrate.py's calibration.json: per scheme (hcm, area)
the pooled eps_cal, nu and their sum as the script reports them, and the same quantities
per seed (eps_cal = max(|1 - p1/median|, |p99/median - 1|) of the C1 ratio; nu = largest
relative deviation of the weighted discharge from its mean over the C2 sweep) with the
mean and a t 95 % interval. H5's trade-off holds when the eps interval of area lies below
hcm's and the nu interval of hcm lies below area's.

Part 2, control (2 x 2 of weights x estimator, GreedyHAP), per (scenario, eta), paired on
seed. Failed episode: deadlock, or throughput below 95 % of MaxPressure's on the same seed,
eta and estimator (the estimator changes the sensing random stream; E1's rule); worst rank;
both failed dropped. Contrasts (first vs second):
  weights    GreedyHAP(hcm, area est.) vs GreedyHAP(area, area est.)
  estimator  GreedyHAP(hcm, count)     vs GreedyHAP(hcm, area est.)
d = ATT(second) - ATT(first), rel = d / ATT(second) (positive: first better). Two-sided
Wilcoxon, rank-biserial, median rel with a BCa interval (percentile if a failed pair makes
it infinite); Holm over the 6 tests within each eta. Verdict: "equivalent" if the interval
lies inside +-mpe_att_relative (a significant but negligible difference is not a direction);
else "first better" / "second better" if Holm p < alpha and the interval excludes 0 on that
side; else "inconclusive". Interaction (descriptive): the weights effect under the count estimator minus
under the area estimator, relative to ATT(hcm, area est.), percentile interval. Table:
median ATT, AQL (vehicles), PWD, throughput, two-wheeler AWT per arm with MaxPressure and
FixedTime; deadlock and unserved counts with Wilson intervals.

  uv run python experiments/E06_weight_vector/analysis.py <runs root> [--manifest m] [--out dir]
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

C2_KEY = {"hcm": "hcm_pcu_per_s", "area": "area_units_per_s"}
CONTRASTS = {"weights": (("hcm", "area"), ("area", "area")),
             "estimator": (("hcm", "count"), ("hcm", "area"))}
TABLE = ["att", "aql_veh", "pwd", "tp", "awt_twowheeler"]


# -- part 1 -----------------------------------------------------------------

def eps_cal(r: dict) -> float:
    med = r["median"]
    return float(max(abs(1 - r["p1"] / med), abs(r["p99"] / med - 1)))


def nu(rows: list, key: str) -> float:
    v = np.array([r[key] for r in rows], float)
    return float(max(abs(v.max() - v.mean()), abs(v.min() - v.mean())) / v.mean())


def t_interval(x: np.ndarray, alpha: float) -> tuple[float, float, float]:
    m = float(x.mean())
    if x.size < 2:
        return m, float("nan"), float("nan")
    h = float(stats.t.ppf(1 - alpha / 2, x.size - 1) * x.std(ddof=1) / np.sqrt(x.size))
    return m, m - h, m + h


def part1(cal: dict, alpha: float) -> tuple[pd.DataFrame, dict]:
    rows = []
    seeds = sorted(cal["c2"]["per_seed"])
    for scheme in ("hcm", "area"):
        e = np.array([eps_cal(cal["c1"][scheme]["per_seed"][s]) for s in seeds])
        n = np.array([nu(cal["c2"]["per_seed"][s]["rows"], C2_KEY[scheme]) for s in seeds])
        for q, x in (("eps_cal", e), ("nu", n), ("total", e + n)):
            m, lo, hi = t_interval(x, alpha)
            pooled = cal["derived"][scheme].get({"eps_cal": "eps_calibrated", "nu": "nu_a5",
                                                 "total": "total_capacity_loss"}[q])
            rows.append({"scheme": scheme, "quantity": q, "pooled": pooled, "seed_mean": m, "ci_lo": lo,
                         "ci_hi": hi, "per_seed": json.dumps([round(float(v), 6) for v in x])})
    df = pd.DataFrame(rows).set_index(["scheme", "quantity"])
    verdict = {"eps_lower_under_area": bool(df.loc[("area", "eps_cal"), "ci_hi"] < df.loc[("hcm", "eps_cal"), "ci_lo"]),
               "nu_lower_under_hcm": bool(df.loc[("hcm", "nu"), "ci_hi"] < df.loc[("area", "nu"), "ci_lo"])}
    verdict["tradeoff_supported"] = verdict["eps_lower_under_area"] and verdict["nu_lower_under_hcm"]
    return df.reset_index(), verdict


# -- part 2 -----------------------------------------------------------------

def failed(x: pd.DataFrame, anchor: pd.DataFrame) -> np.ndarray:
    return (x["deadlock"].to_numpy(float) > 0) | (x["tp"].to_numpy(float) < E1.MIN_TP_FRACTION * anchor["tp"].to_numpy(float))


def median_ci(rel: np.ndarray, n_boot: int, rng: np.random.Generator, alpha: float) -> tuple[float, float, float]:
    med = float(np.median(rel))
    if np.isfinite(rel).all() and np.unique(rel).size > 1:
        r = stats.bootstrap((rel,), np.median, confidence_level=1 - alpha, method="BCa",
                            n_resamples=n_boot, random_state=rng)
        return med, float(r.confidence_interval.low), float(r.confidence_interval.high)
    boots = np.array([np.median(rel[rng.integers(0, rel.size, rel.size)]) for _ in range(n_boot)])
    lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2], method="inverted_cdf")
    return med, float(lo), float(hi)


def arms(ep: pd.DataFrame, sc: str, eta: float) -> dict:
    x = ep[(ep.scenario == sc) & np.isclose(ep.eta, eta)]
    out = {}
    for (drv, w, e), g in x.groupby(["driver", "weight_scheme", "estimator"]):
        key = (w, e) if drv == "GreedyHAP" else (drv if drv == "FixedTime" else f"{drv}/{e}")
        out[key] = g.set_index("seed").sort_index()
    return out


def part2(ep: pd.DataFrame, cfg: dict, rng: np.random.Generator) -> dict:
    alpha = float(cfg["evaluation"]["alpha"])
    mpe = float(cfg["evaluation"]["mpe_att_relative"])
    n_boot = int(cfg["evaluation"]["bootstrap_resamples"])
    tests, inter, table = [], [], []
    fixedtime = {sc: g.set_index("seed").sort_index() for sc, g in ep[ep.driver == "FixedTime"].groupby("scenario")}
    for eta in sorted(ep.eta.unique()):
        fam = []
        for sc in sorted(ep.scenario.unique()):
            a = arms(ep, sc, eta)
            anc = {e: a[f"MaxPressure/{e}"] for e in ("count", "area")}
            for name, (k1, k2) in CONTRASTS.items():
                seeds = a[k1].index.intersection(a[k2].index).intersection(anc[k1[1]].index).intersection(anc[k2[1]].index)
                f, s = a[k1].loc[seeds], a[k2].loc[seeds]
                ff, fs = failed(f, anc[k1[1]].loc[seeds]), failed(s, anc[k2[1]].loc[seeds])
                fa, sa = f["att"].to_numpy(float), s["att"].to_numpy(float)
                d = sa - fa
                rel = d / sa
                d = np.where(ff & ~fs, -np.inf, np.where(fs & ~ff, np.inf, d))
                rel = np.where(ff & ~fs, -np.inf, np.where(fs & ~ff, np.inf, rel))
                keep = ~(ff & fs)
                d, rel = d[keep], rel[keep]
                dw = E1.worst_rank_values(d)
                nz = dw[dw != 0]
                p = float(stats.wilcoxon(nz).pvalue) if nz.size else 1.0
                med, lo, hi = median_ci(rel, n_boot, rng, alpha)
                fam.append({"scenario": sc, "eta": float(eta), "contrast": name, "first": "/".join(k1),
                            "second": "/".join(k2), "n_pairs": int(d.size), "n_failed_first": int(ff.sum()),
                            "n_failed_second": int(fs.sum()), "p": p, "rank_biserial": E1.rank_biserial(dw),
                            "median_rel": med, "ci_lo": lo, "ci_hi": hi,
                            "within_mpe": bool(-mpe < lo and hi < mpe)})
            # interaction, on pairs where no GreedyHAP arm failed
            keys = [("hcm", "count"), ("area", "count"), ("hcm", "area"), ("area", "area")]
            seeds = anc["count"].index.intersection(anc["area"].index)
            for k in keys:
                seeds = seeds.intersection(a[k].index)
            ok = np.ones(len(seeds), bool)
            for k in keys:
                ok &= ~failed(a[k].loc[seeds], anc[k[1]].loc[seeds])
            att = {k: a[k].loc[seeds, "att"].to_numpy(float)[ok] for k in keys}
            v = ((att[("area", "count")] - att[("hcm", "count")]) - (att[("area", "area")] - att[("hcm", "area")])) \
                / att[("hcm", "area")]
            if v.size:
                boots = np.array([np.median(v[rng.integers(0, v.size, v.size)]) for _ in range(n_boot)])
                lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2], method="inverted_cdf")
            else:
                lo = hi = float("nan")
            inter.append({"scenario": sc, "eta": float(eta), "n_pairs": int(v.size),
                          "median": float(np.median(v)) if v.size else float("nan"), "ci_lo": float(lo), "ci_hi": float(hi)})
            rows_t = [("/".join(k) if isinstance(k, tuple) else k, g) for k, g in a.items()]
            if sc in fixedtime and "FixedTime" not in a:
                rows_t.append(("FixedTime", fixedtime[sc]))
            for name, g in rows_t:
                row = {"scenario": sc, "eta": float(eta), "arm": name, "n": len(g)}
                for m in TABLE:
                    if m in g:
                        row[f"median_{m}"] = float(g[m].median())
                for m in ("deadlock", "unserved_demand"):
                    if m in g:
                        k = int((g[m] > 0).sum())
                        row[f"{m}_k"] = k
                        row[f"{m}_lo"], row[f"{m}_hi"] = E1.wilson(k, len(g))
                table.append(row)
        for row, padj in zip(fam, E1.holm([r["p"] for r in fam])):
            row["p_holm"] = padj
            if row["within_mpe"]:
                row["verdict"] = "equivalent"
            elif padj < alpha and row["ci_lo"] > 0:
                row["verdict"] = "first better"
            elif padj < alpha and row["ci_hi"] < 0:
                row["verdict"] = "second better"
            else:
                row["verdict"] = "inconclusive"
            row["primary"] = row["eta"] == 0.6
        tests.extend(fam)
    return {"tests": pd.DataFrame(tests), "interaction": pd.DataFrame(inter), "table": pd.DataFrame(table)}


def analyse(root: Path, man: dict, cfg: dict, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    alpha = float(cfg["evaluation"]["alpha"])
    out = {}
    cal_path = root / man["calibration"]
    if cal_path.exists():
        out["budget"], verdict = part1(json.loads(cal_path.read_text(encoding="utf-8")), alpha)
        out["budget_verdict"] = pd.DataFrame([verdict])
    ep = pd.concat([pd.read_csv(root / rel) for rel in man["episodes"]], ignore_index=True)
    out.update(part2(ep, cfg, rng))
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
    out = args.out or args.root / "E06" / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    for k, df in res.items():
        df.to_csv(out / f"e06_{k}.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        for k in ("budget", "budget_verdict", "tests", "interaction"):
            if k in res:
                print(res[k].to_string(index=False))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
