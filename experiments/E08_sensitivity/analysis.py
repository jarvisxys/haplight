"""
E8 analysis (prereg_DRAFT.md): sensitivity of HAPLight-RL's advantage to one modelling choice
at a time.

Per (scenario, condition, comparator, metric): improvement = (comp - RL) / comp for metrics
where lower is better (ATT, AQL in vehicles, two-wheeler AWT), (RL - comp) / comp for
throughput. It is computed per (training seed, test seed). The classical episodes come from
the condition's training-seed-0 file and are paired with every training seed on the same test
seed, as in E1. A failed episode (deadlock, or throughput below 95 % of MaxPressure's on the
same seed and condition) gives +-inf; both failed gives NaN, and the pair is dropped.
Delta = improvement(condition) - improvement(reference), paired on (training seed, test
seed). The reference is nominal, except for UVH-26, whose reference is the uniform mix. For
dt10, both sides use training seeds 0-2.
Median with a hierarchical bootstrap (E1's bca_median: training seeds, then test seeds).
Verdict on Delta (primary: ATT): robust if the 95 % interval lies inside +-MPE, sensitive if
it lies entirely outside, unclear otherwise.
Also written: the invariance check (classical episodes under the equivalency factor must equal
nominal), PWD at bus occupancy 25 / 35 / 40 from the nominal episodes, failure counts with
Wilson intervals, and each condition's MaxPressure ATT and throughput (load).

  uv run python experiments/E08_sensitivity/analysis.py <runs root> [--manifest m] [--out dir]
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

RL, ANCHOR = "HAPLight-RL", "MaxPressure"
COMPARATORS = ["GreedyHAP", "MaxPressure", "FixedTime"]
METRICS = {"att": True, "aql_veh": True, "awt_twowheeler": True, "tp": False}   # lower is better?
PRIMARY = "att"
EQUIV = ("equiv_m20", "equiv_p20")


def _a(d: dict, key: str) -> np.ndarray:
    return np.asarray(d[key], float)


def load(root: Path, files: dict, eta: str) -> dict:
    """{training seed: raw[eta] dict} for one (condition, scenario)."""
    out = {}
    for s, rel in files.items():
        ev = json.loads((root / rel).read_text(encoding="utf-8"))
        out[int(s)] = ev["raw"][eta]
    return out


def failed(m: dict, anchor: dict) -> np.ndarray:
    return (_a(m, "deadlock") > 0) | (_a(m, "tp") < E1.MIN_TP_FRACTION * _a(anchor, "tp"))


def improvement(raws: dict, comp: str, metric: str, lower: bool, seeds: list) -> dict:
    """{training seed: improvement array over test seeds}, +-inf for one-sided failures, NaN
    when both failed."""
    cls = raws[0]
    c, fc = _a(cls[comp], metric), failed(cls[comp], cls[ANCHOR])
    out = {}
    for s in seeds:
        h, fh = _a(raws[s][RL], metric), failed(raws[s][RL], cls[ANCHOR])
        rel = (c - h) / c if lower else (h - c) / c
        rel = np.where(fh & ~fc, -np.inf, np.where(fc & ~fh, np.inf, rel))
        out[s] = np.where(fh & fc, np.nan, rel)
    return out


def delta(cond: dict, ref: dict) -> list:
    groups = []
    for s in sorted(set(cond) & set(ref)):
        d = cond[s] - ref[s]
        groups.append(d[~np.isnan(d)])
    return groups


def median_ci(groups: list, n_boot: int, rng: np.random.Generator, alpha: float):
    """E1's hierarchical bootstrap with failures kept as +-inf: the bootstrap runs on worst-rank
    substitutes (beyond every finite value), and any result beyond every finite value is
    mapped back to +-inf (a percentile interpolated with a failure is not a real number)."""
    groups = [g for g in groups if g.size]
    allv = np.concatenate(groups) if groups else np.array([])
    fin = np.abs(allv[np.isfinite(allv)])
    top = fin.max() if fin.size else 0.0
    big = 2.0 * (top if top > 0 else 1.0) + 1.0
    sub = [np.where(np.isposinf(g), big, np.where(np.isneginf(g), -big, g)) for g in groups]
    vals = E1.bca_median(sub, n_boot, rng, alpha)
    return tuple(float(np.inf) if v > top else (float(-np.inf) if v < -top else v) for v in vals)


def verdict(lo: float, hi: float, mpe: float) -> str:
    if -mpe < lo and hi < mpe:
        return "robust"
    if lo >= mpe or hi <= -mpe:
        return "sensitive"
    return "unclear"


def sign(lo: float, hi: float) -> str:
    return "above 0" if lo > 0 else ("below 0" if hi < 0 else "straddles 0")


def invariance(data: dict) -> pd.DataFrame:
    rows = []
    for sc, conds in data["conditions"].items():
        nom = conds["nominal"][0]
        for cond in EQUIV:
            if cond not in conds:
                continue
            for name in COMPARATORS:
                same = all(np.array_equal(_a(conds[cond][0][name], k), _a(nom[name], k)) for k in ("att", "tp"))
                rows.append({"scenario": sc, "condition": cond, "method": name, "identical_to_nominal": same})
    return pd.DataFrame(rows)


def pwd_at(m: dict, occ: dict) -> np.ndarray:
    num = sum(occ[c] * _a(m, f"tl_sum_{c}") for c in occ)
    den = sum(occ[c] * _a(m, f"n_trips_{c}") for c in occ)
    return num / den


def bus_occupancy(data: dict, cfg: dict) -> pd.DataFrame:
    base = {c["name"]: float(c["occupancy"]) for c in cfg["fleet"]["classes"]}
    levels = sorted({base["bus"], *map(float, cfg["sensitivity"]["bus_occupancy"])})
    rows = []
    for sc, conds in data["conditions"].items():
        raws = conds["nominal"]
        # sanity: the recomputed PWD at the nominal occupancy equals the stored one
        for r in raws.values():
            assert np.allclose(pwd_at(r[RL], base), _a(r[RL], "pwd"), equal_nan=True), "tl_sum does not reproduce pwd"
        for lv in levels:
            occ = dict(base, bus=lv)
            per = {RL: np.concatenate([pwd_at(r[RL], occ) for r in raws.values()])}
            per.update({n: pwd_at(raws[0][n], occ) for n in COMPARATORS})
            med = {n: float(np.median(v)) for n, v in per.items()}
            ranking = " < ".join(sorted(med, key=med.get))
            for n, v in med.items():
                rows.append({"scenario": sc, "bus_occupancy": lv, "method": n, "median_pwd": v, "ranking": ranking})
    return pd.DataFrame(rows)


def analyse(root: Path, man: dict, cfg: dict, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    alpha = float(cfg["evaluation"]["alpha"])
    mpe = float(cfg["evaluation"]["mpe_att_relative"])
    n_boot = int(cfg["evaluation"]["bootstrap_resamples"])
    eta = str(float(man["eta"]))
    data = {"conditions": {}}
    for cond, per_sc in man["conditions"].items():
        for sc, files in per_sc.items():
            data["conditions"].setdefault(sc, {})[cond] = load(root, files, eta)
    dt10 = {sc: load(root, files, eta) for sc, files in man.get("dt10", {}).items()}

    tests, failures, load_rows = [], [], []
    for sc, conds in data["conditions"].items():
        cases = [(c, conds[c], conds[man["reference"][c]], sorted(conds[c])) for c in man["reference"] if c in conds]
        if sc in dt10:
            dts = sorted(dt10[sc])
            cases.append(("dt10", dt10[sc], conds["nominal"], dts))
        for cond, raws, ref, seeds in cases:
            for comp in COMPARATORS:
                for metric, lower in METRICS.items():
                    if metric not in raws[0][comp]:
                        continue
                    ic = improvement(raws, comp, metric, lower, seeds)
                    ir = improvement(ref, comp, metric, lower, seeds)
                    m_c, lo_c, hi_c = median_ci([v[~np.isnan(v)] for v in ic.values()], n_boot, rng, alpha)
                    m_d, lo_d, hi_d = median_ci(delta(ic, ir), n_boot, rng, alpha)
                    tests.append({"scenario": sc, "condition": cond, "reference": "nominal" if cond == "dt10" else man["reference"][cond],
                                  "comparator": comp, "metric": metric, "primary": metric == PRIMARY,
                                  "improvement": m_c, "imp_lo": lo_c, "imp_hi": hi_c, "imp_sign": sign(lo_c, hi_c),
                                  "delta": m_d, "delta_lo": lo_d, "delta_hi": hi_d,
                                  "verdict": verdict(lo_d, hi_d, mpe)})
        for cond, raws in list(conds.items()) + ([("dt10", dt10[sc])] if sc in dt10 else []):
            anchor = raws[0][ANCHOR]
            load_rows.append({"scenario": sc, "condition": cond, "mp_median_att": float(np.median(_a(anchor, "att"))),
                              "mp_median_tp": float(np.median(_a(anchor, "tp")))})
            groups = {RL: [raws[s][RL] for s in sorted(raws)], **{n: [raws[0][n]] for n in COMPARATORS}}
            for name, eps in groups.items():
                for key in ("deadlock", "unserved_demand"):
                    k = int(sum((_a(e, key) > 0).sum() for e in eps))
                    n = int(sum(len(e[key]) for e in eps))
                    lo, hi = E1.wilson(k, n)
                    failures.append({"scenario": sc, "condition": cond, "method": name, "end_state": key,
                                     "k": k, "n": n, "lo": lo, "hi": hi})
    return {"tests": pd.DataFrame(tests), "invariance": invariance(data),
            "bus_occupancy": bus_occupancy(data, cfg), "failures": pd.DataFrame(failures),
            "load": pd.DataFrame(load_rows)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("root", type=Path, help="runs root (holds E08/...)")
    ap.add_argument("--manifest", type=Path, default=HERE / "manifest.json")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    cfg = load_config(str(ROOT / "configs" / "default.yaml"))
    man = json.loads(args.manifest.read_text(encoding="utf-8"))
    res = analyse(args.root, man, cfg)
    out = args.out or args.root / "E08" / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    pd.set_option("display.width", 250)
    for k, df in res.items():
        df.to_csv(out / f"e08_{k}.csv", index=False)
    t = res["tests"]
    print(t[t.primary].drop(columns=["primary", "metric"]).to_string(index=False))
    print(res["invariance"].to_string(index=False))
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
