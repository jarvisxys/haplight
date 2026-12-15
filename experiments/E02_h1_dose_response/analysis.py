"""
E2 analysis: applies the rule in prereg.md to episodes.csv from
scripts/h1_dose_response.py and writes e02_report.json beside it.

  uv run python experiments/E02_h1_dose_response/analysis.py results/E02/episodes.csv
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.stats import bootstrap, page_trend_test, spearmanr

ROOT = Path(__file__).resolve().parents[2]
MPE = yaml.safe_load((ROOT / "configs" / "default.yaml").read_text())["evaluation"]["mpe_aql_relative"]
UNITS = {"aql_veh": "vehicles", "aql": "weight units"}
ALPHA = 0.05


def median_ci(x) -> tuple[float, float, float]:
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    if len(x) < 3 or np.ptp(x) == 0:
        m = float(np.median(x)) if len(x) else float("nan")
        return m, m, m
    res = bootstrap((x,), np.median, n_resamples=10_000, method="BCa",
                    random_state=np.random.default_rng(0))
    return float(np.median(x)), float(res.confidence_interval.low), float(res.confidence_interval.high)


def holm(pvals: dict) -> dict:
    keys = sorted(pvals, key=pvals.get)
    m = len(keys)
    out, running = {}, 0.0
    for k_i, k in enumerate(keys):
        running = max(running, min(1.0, (m - k_i) * pvals[k]))
        out[k] = running
    return out


def paired(df: pd.DataFrame, a: str, b: str, col: str) -> pd.DataFrame:
    """r = (col_b - col_a) / col_b per (dispersion, seed): positive favours `a`."""
    p = df.pivot_table(index=["dispersion", "seed"], columns="controller", values=col)
    return ((p[b] - p[a]) / p[b]).rename("r").reset_index()


def analyse_eta(df: pd.DataFrame) -> dict:
    levels = sorted(df["dispersion"].unique())
    out = {"units": {}, "fixed_time": {}, "secondary": {}, "spillback": {}}
    pvals = {}
    for col in UNITS:
        r = paired(df, "GreedyHAP", "MaxPressure", col)
        mat = r.pivot(index="seed", columns="dispersion", values="r")[levels].dropna()
        page = page_trend_test(mat.to_numpy())
        pvals[col] = float(page.pvalue)
        per_level = {f"{d:g}": dict(zip(("median", "lo", "hi"), median_ci(r[r["dispersion"] == d]["r"])))
                     for d in levels}
        d0 = per_level[f"{levels[0]:g}"]
        out["units"][col] = {
            "page_L": float(page.statistic), "page_p": float(page.pvalue), "n_blocks": len(mat),
            "per_level": per_level,
            "zero_at_d0": bool(-MPE <= d0["lo"] and d0["hi"] <= MPE),
            "spearman_d_r": float(spearmanr(r["dispersion"], r["r"]).correlation),
        }
    for col, p in holm(pvals).items():
        u = out["units"][col]
        u["page_p_holm"] = p
        u["trend"] = bool(p < ALPHA)
        u["supported"] = bool(u["trend"] and u["zero_at_d0"])

    for col in ("att", "pwd"):
        r = paired(df, "GreedyHAP", "MaxPressure", col)
        out["secondary"][f"hap_vs_mp_{col}"] = {
            f"{d:g}": dict(zip(("median", "lo", "hi"), median_ci(r[r["dispersion"] == d]["r"]))) for d in levels}
    if "FixedTime" in set(df["controller"]):
        for col in ("aql_veh", "aql", "att"):
            r = paired(df, "GreedyHAP", "FixedTime", col)
            out["fixed_time"][f"hap_vs_ft_{col}"] = {
                f"{d:g}": dict(zip(("median", "lo", "hi"), median_ci(r[r["dispersion"] == d]["r"]))) for d in levels}
        out["fixed_time"]["median_by_level"] = (
            df[df["controller"] == "FixedTime"].groupby("dispersion")[["aql_veh", "aql", "att"]]
            .median().round(3).rename(index=lambda d: f"{d:g}").to_dict(orient="index"))
    g = df.groupby(["controller", "dispersion"])
    out["spillback"] = {
        "upstream_blocked_s_mean": {f"{c}/{d:g}": float(v) for (c, d), v in g["upstream_blocked_s"].mean().items()},
        "gridlocks": {f"{c}/{d:g}": int(v) for (c, d), v in g["gridlock"].sum().items() if v},
        "any_spillback": bool((df["upstream_blocked_s"] > 0).any()),
    }
    sup = [c for c in UNITS if out["units"][c]["supported"]]
    out["verdict"] = ("supported" if len(sup) == len(UNITS)
                      else f"partly supported ({UNITS[sup[0]]})" if sup else "not supported")
    return out


def main() -> int:
    path = Path(sys.argv[1])
    df = pd.read_csv(path)
    rep = {"mpe": MPE, "by_eta": {}}
    for eta, g in df.groupby("eta"):
        rep["by_eta"][f"{eta:g}"] = analyse_eta(g)
    rep["primary_verdict"] = rep["by_eta"].get("0", {}).get("verdict")
    out = path.with_name("e02_report.json")
    out.write_text(json.dumps(rep, indent=2))
    for eta, r in rep["by_eta"].items():
        print(f"\n== eta {eta}: {r['verdict']}")
        for col, u in r["units"].items():
            lv = "  ".join(f"d{d}: {v['median']:+.3f} [{v['lo']:+.3f},{v['hi']:+.3f}]" for d, v in u["per_level"].items())
            print(f"{col:8} Page p={u['page_p']:.4f} (Holm {u['page_p_holm']:.4f}) zero@d0={u['zero_at_d0']}  {lv}")
        print("spillback any:", r["spillback"]["any_spillback"], " gridlocks:", r["spillback"]["gridlocks"])
    print("\nPRIMARY (eta 0):", rep["primary_verdict"])
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
