"""
E1 analysis (prereg.md, decisions 0020 and 0021).

Input: the pulled E1 run root and its manifest.json (written by make_jobs.py main): per
scenario, one evaluate_policy output per training seed (test seeds 2000-2029, eta 0 and
0.6) and the training logs.

Per (scenario, eta, metric in {att, aql}), HAPLight-RL against every other column:
  - paired differences d = comparator - HAPLight-RL over (training seed, test seed) pairs
    (lower is better, so d > 0 favours HAPLight-RL); relative difference d / comparator;
  - a failed episode (deadlock, or stranded demand: throughput below 95 % of MaxPressure's
    on the same file and seed) takes the worst rank: +inf against the method that failed;
    a pair where both failed ties and is dropped;
  - one-sided Wilcoxon signed-rank (HAPLight-RL better), Holm within the family (scenario,
    eta, metric); matched-pairs rank-biserial; median relative difference with a
    hierarchical BCa bootstrap CI (training seeds, then test seeds within);
  - H2a (GreedyHAP) and H2c (FixedTime) are supported when Holm p < alpha and the median
    relative improvement >= the MPE; H2b (learned baselines) when Holm p < alpha.
Also: deadlock / unserved / stranded counts with Wilson CIs and exact McNemar on paired
deadlock events (descriptive), the training-budget check (Theil-Sen slope of mean_return
over the last 10 iterations per run; flag when the median run's CI is above zero), and the
report-only S3 min-green-20 table, and the descriptive levels (median and quartiles per method)
for the main table (e01_levels.csv).

  uv run python experiments/E01_main_comparison/analysis.py <run root> [--out <dir>]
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

OURS = "HAPLight-RL"
ANCHOR = "MaxPressure"            # stranded-demand reference (0021 item 4)
MIN_TP_FRACTION = 0.95
METRICS = ("att", "aql")
H2A, H2C = "GreedyHAP", "FixedTime"
LEARNED = {"MPLight", "PressLight", "CoLight-variant (single-hop attn)", "Advanced-MPLight", "IPPO", "Com-MP"}
TAIL_ITERS = 10


def failed_flags(raw: dict, name: str) -> np.ndarray:
    m, a = raw[name], raw[ANCHOR]
    dl = np.asarray(m["deadlock"], dtype=float) > 0
    stranded = np.asarray(m["tp"], dtype=float) < MIN_TP_FRACTION * np.asarray(a["tp"], dtype=float)
    return dl | stranded


def paired(evals: dict, eta: str, metric: str, comp: str):
    """Per training seed: arrays of d and rel over test seeds (both-failed pairs dropped)."""
    out = {}
    for seed, ev in evals.items():
        raw = ev["raw"][eta]
        if comp not in raw:
            return None
        h, c = np.asarray(raw[OURS][metric], float), np.asarray(raw[comp][metric], float)
        fh, fc = failed_flags(raw, OURS), failed_flags(raw, comp)
        d = c - h
        rel = np.divide(d, c, out=np.full_like(d, np.nan), where=c != 0)
        d = np.where(fh & ~fc, -np.inf, np.where(fc & ~fh, np.inf, d))
        rel = np.where(fh & ~fc, -np.inf, np.where(fc & ~fh, np.inf, rel))
        keep = ~(fh & fc)
        out[seed] = (d[keep], rel[keep])
    return out


def worst_rank_values(d: np.ndarray) -> np.ndarray:
    """Replace +-inf by a value beyond every finite |d|, so the failed pairs take the
    largest ranks with their sign."""
    fin = np.abs(d[np.isfinite(d)])
    big = 2.0 * (fin.max() if fin.size else 1.0) + 1.0
    return np.where(np.isposinf(d), big, np.where(np.isneginf(d), -big, d))


def rank_biserial(d: np.ndarray) -> float:
    d = d[d != 0]
    if d.size == 0:
        return float("nan")
    r = stats.rankdata(np.abs(d))
    return float((r[d > 0].sum() - r[d < 0].sum()) / r.sum())


def bca_median(groups: list, n_boot: int, rng: np.random.Generator, alpha: float = 0.05):
    """Hierarchical bootstrap of the median: resample groups (training seeds), then pairs
    within each. BCa with the jackknife over groups; percentile if acceleration is undefined."""
    groups = [g for g in groups if g.size]
    allv = np.concatenate(groups) if groups else np.array([])
    if allv.size == 0:
        return float("nan"), float("nan"), float("nan")
    theta = float(np.median(allv))
    G = len(groups)
    boots = np.empty(n_boot)
    for b in range(n_boot):
        pick = rng.integers(0, G, G)
        boots[b] = np.median(np.concatenate([groups[i][rng.integers(0, groups[i].size, groups[i].size)] for i in pick]))
    lo_q, hi_q = alpha / 2, 1 - alpha / 2
    finite = np.isfinite(boots).all() and math.isfinite(theta)
    if finite and G >= 2:
        prop = (np.sum(boots < theta) + 0.5 * np.sum(boots == theta)) / n_boot
        prop = min(max(prop, 1.0 / n_boot), 1 - 1.0 / n_boot)
        z0 = stats.norm.ppf(prop)
        jack = np.array([np.median(np.concatenate([g for j, g in enumerate(groups) if j != i])) for i in range(G)])
        dif = jack.mean() - jack
        den = 6.0 * (np.sum(dif ** 2) ** 1.5)
        if np.all(np.isfinite(jack)) and den > 0:
            a = float(np.sum(dif ** 3) / den)
            zl, zh = stats.norm.ppf(lo_q), stats.norm.ppf(hi_q)
            lo_q = stats.norm.cdf(z0 + (z0 + zl) / (1 - a * (z0 + zl)))
            hi_q = stats.norm.cdf(z0 + (z0 + zh) / (1 - a * (z0 + zh)))
    return theta, float(np.quantile(boots, lo_q)), float(np.quantile(boots, hi_q))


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


def tests(evals: dict, scenario: str, cfg: dict, rng: np.random.Generator) -> pd.DataFrame:
    ev0 = next(iter(evals.values()))
    alpha = float(cfg["evaluation"]["alpha"])
    mpe = {"att": float(cfg["evaluation"]["mpe_att_relative"]), "aql": float(cfg["evaluation"]["mpe_aql_relative"])}
    n_boot = int(cfg["evaluation"]["bootstrap_resamples"])
    rows = []
    for eta in ev0["raw"]:
        comps = [c for c in ev0["raw"][eta] if c != OURS]
        for metric in METRICS:
            fam = []
            for comp in comps:
                pr = paired(evals, eta, metric, comp)
                if pr is None:
                    continue
                d = np.concatenate([v[0] for v in pr.values()])
                rel_groups = [v[1] for v in pr.values()]
                dw = worst_rank_values(d)
                nz = dw[dw != 0]
                p = float(stats.wilcoxon(nz, alternative="greater").pvalue) if nz.size else 1.0
                med, lo, hi = bca_median(rel_groups, n_boot, rng)
                fam.append({"scenario": scenario, "eta": float(eta), "metric": metric, "comparator": comp,
                            "n_pairs": int(d.size), "n_worst_rank_ours": int(np.isneginf(d).sum()),
                            "n_worst_rank_comp": int(np.isposinf(d).sum()), "p": p,
                            "rank_biserial": rank_biserial(dw), "median_rel": med, "ci_lo": lo, "ci_hi": hi})
            for row, padj in zip(fam, holm([r["p"] for r in fam])):
                row["p_holm"] = padj
                comp = row["comparator"]
                if comp in (H2A, H2C):
                    row["hypothesis"] = "H2a" if comp == H2A else "H2c"
                    row["supported"] = bool(padj < alpha and row["median_rel"] >= mpe[metric])
                elif comp in LEARNED:
                    row["hypothesis"] = "H2b"
                    row["supported"] = bool(padj < alpha)
                else:
                    row["hypothesis"], row["supported"] = "", None
                rows.append(row)
    return pd.DataFrame(rows)


def safety(evals: dict, scenario: str) -> pd.DataFrame:
    ev0 = next(iter(evals.values()))
    rows = []
    for eta in ev0["raw"]:
        for name in ev0["raw"][eta]:
            dl, un, st, inn, n = [], [], [], [], 0
            for ev in evals.values():
                raw = ev["raw"][eta]
                dl.append(np.asarray(raw[name]["deadlock"], float) > 0)
                un.append(np.asarray(raw[name]["unserved_demand"], float) > 0)
                st.append(np.asarray(raw[name]["tp"], float) < MIN_TP_FRACTION * np.asarray(raw[ANCHOR]["tp"], float))
                inn.append(np.asarray(raw[name]["in_network_end"], float))
            dl, un, st, inn = (np.concatenate(x) for x in (dl, un, st, inn))
            n = dl.size
            row = {"scenario": scenario, "eta": float(eta), "method": name, "n": n,
                   "deadlock": int(dl.sum()), "deadlock_lo": wilson(int(dl.sum()), n)[0],
                   "deadlock_hi": wilson(int(dl.sum()), n)[1], "unserved": int(un.sum()),
                   "stranded": int(st.sum()), "in_network_end_mean": float(inn.mean())}
            if name != OURS:
                ours = np.concatenate([np.asarray(ev["raw"][eta][OURS]["deadlock"], float) > 0 for ev in evals.values()])
                b, c = int((ours & ~dl).sum()), int((~ours & dl).sum())
                row["mcnemar_ours_only"], row["mcnemar_comp_only"] = b, c
                row["mcnemar_p"] = float(stats.binomtest(b, b + c, 0.5).pvalue) if b + c else 1.0
            rows.append(row)
    return pd.DataFrame(rows)


LEVEL_KEYS = ("att", "aql", "aql_veh", "att_ins", "tp", "awt", "pwd")


def levels(evals: dict, scenario: str) -> pd.DataFrame:
    """Descriptive levels for the main table (prereg, Reporting): per (eta, method), the median
    and quartiles of each metric over every episode of every evaluation file. No test."""
    ev0 = next(iter(evals.values()))
    rows = []
    for eta in ev0["raw"]:
        for name in ev0["raw"][eta]:
            row = {"scenario": scenario, "eta": float(eta), "method": name}
            for key in LEVEL_KEYS:
                if key not in ev0["raw"][eta][name]:
                    continue
                v = np.concatenate([np.asarray(ev["raw"][eta][name][key], float) for ev in evals.values()])
                row["n"] = int(v.size)
                row[f"{key}_median"] = float(np.median(v))
                row[f"{key}_q25"], row[f"{key}_q75"] = (float(q) for q in np.percentile(v, [25, 75]))
            rows.append(row)
    return pd.DataFrame(rows)


def budget_check(root: Path, scenario: str, logs: dict) -> pd.DataFrame:
    rows = []
    for method, globs in logs.items():
        slopes = []
        for g in globs:
            hits = sorted(root.glob(g))
            if len(hits) != 1:
                raise FileNotFoundError(f"{g}: expected one match, found {len(hits)}")
            y = pd.read_csv(hits[0]).sort_values("iteration")["mean_return"].to_numpy(float)[-TAIL_ITERS:]
            if y.size < 3:
                slopes.append((float("nan"),) * 3)
                continue
            ts = stats.theilslopes(y, np.arange(y.size))
            slopes.append((ts.slope, ts.low_slope, ts.high_slope))
        slopes.sort(key=lambda t: (math.isnan(t[0]), t[0]))
        s, lo, hi = slopes[len(slopes) // 2]
        rows.append({"scenario": scenario, "method": method, "n_runs": len(slopes), "median_run_slope": s,
                     "ci_lo": lo, "ci_hi": hi, "possibly_undertrained": bool(lo > 0)})
    return pd.DataFrame(rows)


def mingreen_table(root: Path, rel: str, s3_evals: dict) -> pd.DataFrame:
    ev = json.loads((root / rel).read_text(encoding="utf-8"))
    raw20 = ev["raw"]["0.6"]
    raw10 = next(iter(s3_evals.values()))["raw"]["0.6"]
    rows = []
    for name in raw20:
        if name == OURS or name in LEARNED:
            continue  # policies were trained at min green 10 s; not reported (0021 item 5)
        rows.append({"controller": name,
                     "att_median_g10": float(np.median(raw10[name]["att"])) if name in raw10 else float("nan"),
                     "att_median_g20": float(np.median(raw20[name]["att"])),
                     "aql_median_g10": float(np.median(raw10[name]["aql"])) if name in raw10 else float("nan"),
                     "aql_median_g20": float(np.median(raw20[name]["aql"])),
                     "deadlock_g20": int(np.sum(raw20[name]["deadlock"]))})
    return pd.DataFrame(rows)


def main(root: Path, out: Path) -> int:
    cfg = load_config(str(ROOT / "configs" / "default.yaml"))
    man = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    rng = np.random.default_rng(20261217)
    out.mkdir(parents=True, exist_ok=True)
    T, S, B, L, s3_evals = [], [], [], [], None
    for sc, spec in man["scenarios"].items():
        evals = {}
        for seed, rel in spec["evaluations"].items():
            ev = json.loads((root / rel).read_text(encoding="utf-8"))
            if ev["seeds"] != man["test_seeds"]:
                raise ValueError(f"{rel}: test seeds differ from the manifest")
            evals[seed] = ev
        if sc == "s3":
            s3_evals = evals
        T.append(tests(evals, sc, cfg, rng))
        S.append(safety(evals, sc))
        L.append(levels(evals, sc))
        B.append(budget_check(root, sc, spec["train_logs"]))
    tests_df, safety_df, budget_df = pd.concat(T), pd.concat(S), pd.concat(B)
    tests_df.to_csv(out / "e01_tests.csv", index=False)
    safety_df.to_csv(out / "e01_safety.csv", index=False)
    budget_df.to_csv(out / "e01_budget.csv", index=False)
    pd.concat(L).to_csv(out / "e01_levels.csv", index=False)
    if man.get("s3_mingreen20") and s3_evals:
        mg = mingreen_table(root, man["s3_mingreen20"], s3_evals)
        mg.to_csv(out / "e01_s3_mingreen20.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(tests_df[tests_df["hypothesis"] != ""][["scenario", "eta", "metric", "comparator", "hypothesis", "n_pairs",
                                                      "median_rel", "ci_lo", "ci_hi", "p_holm", "supported"]].to_string(index=False))
        print(budget_df.to_string(index=False))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    raise SystemExit(main(a.root, a.out or a.root / "analysis"))
