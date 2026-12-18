"""
E7 analysis (prereg.md): fairness across vehicle classes on E1's test episodes. Runs no
episodes; reads E1's run root and manifest.json (experiments/E01_main_comparison/make_jobs.py).

Primary (the two-wheeler penalty check), per (scenario, eta), method m in METHODS and
comparator c in COMPARATORS, over (training seed, test seed) pairs:
    P = [AWT_2W(m) / AWT_2W(c)] / [AWT(m) / AWT(c)]
Pairs where either episode failed (deadlock, or stranded demand: throughput below 95 % of
MaxPressure's on the same seed; E1's rule) are excluded and counted. The median of P gets a
hierarchical BCa interval (E1's bootstrap: training seeds, then test seeds within) at the
Bonferroni level alpha / (number of (m, c) pairs in the family). Verdict: "penalty" if the
interval lies above 1 + mpe_att_relative, "no penalty" if it lies below it, otherwise
"inconclusive". Classical methods have no training seed: their pairs come from one
evaluation file (they are identical in every file).

Secondary, same statistic without a verdict: auto-rickshaws (P with AWT_auto). Descriptive:
bus ratio AWT_bus(m)/AWT_bus(c) and PWD ratio; per-class AWT medians; Gini (overall and per
class) and PWD paired differences against each comparator with BCa intervals.

  uv run python experiments/E07_fairness/analysis.py <E1 run root> [--out <dir>]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
from src.config import load_config  # noqa: E402

_spec = importlib.util.spec_from_file_location("e01_analysis", ROOT / "experiments/E01_main_comparison/analysis.py")
E1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(E1)

METHODS = ["HAPLight-RL", "GreedyHAP", "GreedyHAP-SA"]
COMPARATORS = ["MaxPressure", "FixedTime"]
LEARNED = {"HAPLight-RL"}
CLASSES = ["twowheeler", "auto", "car", "bus", "truck"]
GINI = ["gini_overall", "gini_2w", "gini_auto", "gini_car", "gini_bus", "gini_truck"]
ETAS = ["0.0", "0.6"]


def _arr(raw: dict, name: str, key: str) -> np.ndarray:
    return np.asarray(raw[name][key], float)


def groups_for(evals: dict, eta: str, m: str, c: str, fn) -> tuple[list, int, int]:
    """Per training seed (one group if neither method is learned): fn(raw, ok) values on the
    pairs where neither episode failed. Returns (groups, n_pairs, n_excluded)."""
    files = list(evals.values()) if (m in LEARNED or c in LEARNED) else [next(iter(evals.values()))]
    groups, n, x = [], 0, 0
    for ev in files:
        raw = ev["raw"][eta]
        ok = ~(E1.failed_flags(raw, m) | E1.failed_flags(raw, c))
        vals = np.asarray(fn(raw), float)[ok]
        vals = vals[np.isfinite(vals)]
        groups.append(vals)
        n += vals.size
        x += int((~ok).sum())
    return groups, n, x


def penalty(cls: str, m: str, c: str):
    def fn(raw):
        return (_arr(raw, m, f"awt_{cls}") / _arr(raw, c, f"awt_{cls}")) / (_arr(raw, m, "awt") / _arr(raw, c, "awt"))
    return fn


def ratio(key: str, m: str, c: str):
    return lambda raw: _arr(raw, m, key) / _arr(raw, c, key)


def diff(key: str, m: str, c: str):
    return lambda raw: _arr(raw, m, key) - _arr(raw, c, key)


def analyse(evals_by_sc: dict, cfg: dict, rng: np.random.Generator) -> dict:
    n_boot = int(cfg["evaluation"]["bootstrap_resamples"])
    alpha = float(cfg["evaluation"]["alpha"])
    margin = 1.0 + float(cfg["evaluation"]["mpe_att_relative"])
    pairs = [(m, c) for m in METHODS for c in COMPARATORS]
    a_family = alpha / len(pairs)
    prim, sec, desc, levels = [], [], [], []
    for sc, evals in evals_by_sc.items():
        for eta in ETAS:
            for m, c in pairs:
                g, n, x = groups_for(evals, eta, m, c, penalty("twowheeler", m, c))
                med, lo, hi = E1.bca_median(g, n_boot, rng, alpha=a_family)
                verdict = "penalty" if lo > margin else ("no penalty" if hi < margin else "inconclusive")
                prim.append(dict(scenario=sc, eta=float(eta), method=m, comparator=c, n_pairs=n, n_excluded=x,
                                 median_P=med, ci_lo=lo, ci_hi=hi, ci_level=1 - a_family, verdict=verdict))
                g, n, x = groups_for(evals, eta, m, c, penalty("auto", m, c))
                med, lo, hi = E1.bca_median(g, n_boot, rng, alpha=a_family)
                sec.append(dict(scenario=sc, eta=float(eta), method=m, comparator=c, cls="auto", n_pairs=n,
                                median_P=med, ci_lo=lo, ci_hi=hi))
                for key, fn in [("awt_bus_ratio", ratio("awt_bus", m, c)), ("pwd_ratio", ratio("pwd", m, c))] + \
                        [(f"{k}_diff", diff(k, m, c)) for k in GINI + ["pwd"]]:
                    g, n, _ = groups_for(evals, eta, m, c, fn)
                    med, lo, hi = E1.bca_median(g, n_boot, rng, alpha=alpha)
                    desc.append(dict(scenario=sc, eta=float(eta), method=m, comparator=c, quantity=key,
                                     n_pairs=n, median=med, ci_lo=lo, ci_hi=hi))
            for name in METHODS + COMPARATORS:
                files = list(evals.values()) if name in LEARNED else [next(iter(evals.values()))]
                for cls in CLASSES + [None]:
                    key = "awt" if cls is None else f"awt_{cls}"
                    v = np.concatenate([_arr(ev["raw"][eta], name, key) for ev in files])
                    levels.append(dict(scenario=sc, eta=float(eta), method=name, cls=cls or "all",
                                       median_awt=float(np.nanmedian(v))))
    return {"primary": pd.DataFrame(prim), "secondary": pd.DataFrame(sec),
            "descriptive": pd.DataFrame(desc), "levels": pd.DataFrame(levels)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path, help="E1 run root (holds manifest.json)")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    cfg = load_config(str(ROOT / "configs" / "default.yaml"))
    man = json.loads((args.root / "manifest.json").read_text(encoding="utf-8"))
    evals_by_sc = {}
    for sc, spec in man["scenarios"].items():
        evals_by_sc[sc] = {s: json.loads((args.root / rel).read_text(encoding="utf-8"))
                           for s, rel in spec["evaluations"].items()}
    res = analyse(evals_by_sc, cfg, np.random.default_rng(20261218))
    out = args.out or args.root / "analysis_e07"
    out.mkdir(parents=True, exist_ok=True)
    for k, df in res.items():
        df.to_csv(out / f"e07_{k}.csv", index=False)
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print(res["primary"].to_string(index=False))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
