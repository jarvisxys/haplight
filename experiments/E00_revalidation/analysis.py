"""
E0 analysis: applies the pre-registered rules R1-R6 (prereg.md) to the E0 outputs
and writes e0_report.json next to them. Changes nothing in the repository: the
report feeds decision record 0005.

Usage:  uv run python experiments/E00_revalidation/analysis.py D:/haplight-data/runs/server/E0
Expected layout under the root: c1c2/calibration.json, capacity_s1.json,
capacity_s2.json, abar/a_bar_s1_arterial.json, abar/a_bar_s2_grid.json,
filter_B.json, occupancy/{samples.parquet, movements.parquet, episodes.csv}.
"""
from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

REL_MIN = 0.02          # R1/R2: 2 % relative (the plan's MPE convention)
R2_FRACTION = 0.10      # R2: share of movements meeting R1 individually
A5_MIN_SEEDS = 4        # R3
B_CV_MAX = 10.0         # R4, percent
SCALE_BAND = (0.85, 1.15)   # R5 validity band for the max true visible occupancy
THETAS = [0.10, 0.15, 0.25]  # R5: 0.15 is the value, the others are sensitivity
SCENARIO_KEY = {"s1": "s1_arterial", "s2": "s2_grid"}


def ci_rule(per_seed: list[float], current: float) -> dict:
    x = np.asarray(per_seed, dtype=float)
    mean = float(x.mean())
    half = float(stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))) if len(x) > 1 else float("inf")
    rel = abs(mean - current) / abs(current) if current else float("inf")
    replace = abs(mean - current) > half and rel > REL_MIN
    return {"current": current, "per_seed": x.tolist(), "mean": mean, "ci95_half": half,
            "rel_change": rel, "replace": bool(replace)}


def r1_capacity(root: Path, cfg: dict) -> dict:
    from scripts.calibrate_demand import offered_veh_h, scale_for_vc  # noqa: F401

    out = {}
    for sc, key in SCENARIO_KEY.items():
        res = json.loads((root / f"capacity_{sc}.json").read_text())["results"][key]
        grid, per = res["scale_grid"], res["throughput_per_seed"]
        idx = [grid.index(s) for s in res["plateau_scales"]]
        n_seeds = max(len(per[i]) for i in idx)
        per_seed = [float(np.mean([per[i][k] for i in idx if k < len(per[i])])) for k in range(n_seeds)]
        r = ci_rule(per_seed, float(cfg["demand"]["capacity_veh_per_h"][key]))
        r["knee_found"] = res["knee_found"]
        r["plateau_scales"] = res["plateau_scales"]
        if not res["knee_found"]:
            r["replace"] = False
            r["note"] = "no plateau: re-run with the extended grid (prereg)"
        if r["replace"]:
            r["new_scale_nominal"] = scale_for_vc(0.85, r["mean"], res["n_od"])
            r["new_scale_surge"] = scale_for_vc(1.05, r["mean"], res["n_od"])
        r["current_scale_nominal"] = cfg["demand"]["scale_nominal"][key]
        r["current_scale_surge"] = cfg["demand"]["scale_surge"][key]
        out[key] = r
    return out


def r1_c1c2(root: Path, cfg: dict) -> dict:
    from scripts import calibrate
    from src.hap import Fleet

    cal = json.loads((root / "c1c2" / "calibration.json").read_text())
    sig = inspect.signature(calibrate.build_network).parameters
    width_m = sig["lanes"].default * sig["lane_width"].default
    unit = {"hcm": "hcm_pcu_per_s", "area": "area_units_per_s"}[cfg["fleet"]["weight_scheme"]]
    seeds = sorted(cal["c2"]["per_seed"], key=int)
    pmw = [float(np.mean([r[unit] for r in cal["c2"]["per_seed"][s]["rows"]])) / width_m for s in seeds]
    out = {"per_metre_width": ci_rule(pmw, float(cfg["hap"]["saturation_flow"]["per_metre_width"]))}
    out["per_metre_width"].update({"unit": unit, "approach_width_m": width_m})

    fleet = Fleet.from_config(cfg, weight_scheme="hcm")
    c1 = cal["c1"]["hcm"]["per_seed"]
    abar = [fleet.a_bar_star * c1[s]["median"] for s in sorted(c1, key=int)]
    out["a_bar_calibrated_hcm"] = ci_rule(abar, float(cfg["fleet"]["a_bar_calibrated"]["hcm"]))
    out["a_bar_calibrated_hcm"]["a_bar_star"] = fleet.a_bar_star
    out["c1_bound_respected_per_seed"] = {s: c1[s]["bound_respected"] for s in c1}
    out["c1_measured_epsilon_per_seed"] = {s: c1[s]["measured_epsilon"] for s in c1}

    # R3: A5 per seed, and nu per seed in the configured unit.
    per_seed_a5 = cal["c2"]["a5_supported_per_seed"]
    nus = []
    for s in seeds:
        v = np.array([r[unit] for r in cal["c2"]["per_seed"][s]["rows"]])
        nus.append(float(max(v.max() - v.mean(), v.mean() - v.min()) / v.mean()))
    n_ok = sum(bool(v) for v in per_seed_a5.values())
    out["r3_a5"] = {"supported_per_seed": per_seed_a5, "n_supported": n_ok,
                    "supported": n_ok >= A5_MIN_SEEDS, "nu_per_seed": nus,
                    "nu_range": [min(nus), max(nus)]}
    return out


def r2_abar(root: Path) -> dict:
    out = {}
    for key in SCENARIO_KEY.values():
        res = json.loads((root / "abar" / f"a_bar_{key}.json").read_text())
        per_seed, cur = res["per_seed"], res.get("installed", {})
        common = sorted(set.intersection(*[set(a) for a in per_seed.values()]) & set(cur))
        rows = [ci_rule([per_seed[s][mv] for s in per_seed], cur[mv]) for mv in common]
        rel = np.array([r["rel_change"] for r in rows])
        frac = float(np.mean([r["replace"] for r in rows])) if rows else 0.0
        out[key] = {"n_movements": len(common), "median_rel_change": float(np.median(rel)) if rows else None,
                    "max_rel_change": float(rel.max()) if rows else None,
                    "fraction_meeting_r1": frac,
                    "replace": bool(rows) and (float(np.median(rel)) > REL_MIN or frac > R2_FRACTION)}
    return out


def r4_filter(root: Path) -> dict:
    res = json.loads((root / "filter_B.json").read_text())
    return {sc: {**v, "use_seed_mean": v["cv_pct"] > B_CV_MAX} for sc, v in res["summary"].items()}


def r5_r6_occupancy(root: Path, cfg: dict) -> dict:
    occ = root / "occupancy"
    s = pd.read_parquet(occ / "samples.parquet")
    mv = pd.read_parquet(occ / "movements.parquet")
    static = mv.drop_duplicates(["scenario", "mv_idx"]).set_index(["scenario", "mv_idx"])
    check = mv.groupby(["scenario", "mv_idx"])[["storage", "visible_frac"]].nunique()
    assert (check <= 1).all().all(), "per-movement storage differs between episodes"
    s = s.join(static[["storage", "visible_frac", "intersection"]], on=["scenario", "mv_idx"])
    s_vis = s["storage"] * s["visible_frac"]
    s["true_vis"] = s["true_q"] / s_vis

    stress = s[np.isclose(s["vc"], max(s["vc"].unique()))]
    max_true_vis = float(stress["true_vis"].max())
    in_band = SCALE_BAND[0] <= max_true_vis <= SCALE_BAND[1]
    kappa = 1.0 if in_band else float(stress["true_vis"].quantile(0.999))
    out = {"r5": {"max_true_visible_occupancy_at_top_vc": max_true_vis, "in_band": in_band,
                  "band": list(SCALE_BAND), "kappa": kappa,
                  "max_true_visible_by_scenario": stress.groupby("scenario")["true_vis"].max().to_dict()}}

    keys = ["scenario", "vc", "seed", "driver", "step", "intersection"]
    rates = []
    for scale, col, div in (("edge", "worst_down_edge", 1.0), ("corrected", "worst_down_vis", kappa)):
        worst = s[col] / div
        for theta in THETAS:
            active = s["has_down"] & ((1.0 - worst) < theta)
            per_dec = active.groupby([s[k] for k in keys]).any().rename("active").reset_index()
            r = per_dec.groupby(["scenario", "vc", "driver"])["active"].mean().rename("activation_rate")
            rates.append(r.reset_index().assign(scale=scale, theta=theta))
    out["r5"]["activation"] = pd.concat(rates).to_dict(orient="records")

    thr = float(cfg["hap"]["spillback_threshold"])
    s["over_edge"] = s["true_q"] >= thr * s["storage"]
    s["over_vis"] = s["true_vis"] >= thr / kappa
    sp = s.groupby(["scenario", "vc", "driver"])[["over_edge", "over_vis"]].mean().reset_index()
    out["r6"] = {"threshold": thr, "fractions": sp.to_dict(orient="records"),
                 "edge_scale_never_fires": bool(sp["over_edge"].max() == 0.0)}

    ep = pd.read_csv(occ / "episodes.csv")
    out["episodes"] = (ep.groupby(["scenario", "vc", "driver"])
                         .agg(att_median=("att", "median"), aql_median=("aql", "median"),
                              gridlock=("gridlock", "sum"), n=("gridlock", "size"))
                         .reset_index().to_dict(orient="records"))
    return out


def main(root: Path) -> int:
    cfg = yaml.safe_load((ROOT / "configs" / "default.yaml").read_text())
    c1c2 = r1_c1c2(root, cfg) if (root / "c1c2").exists() else {"c1c2": "not run (E0b)"}
    report = {"r1_capacity": r1_capacity(root, cfg), **c1c2, "r2_abar": r2_abar(root),
              "r4_filter_B": r4_filter(root), **r5_r6_occupancy(root, cfg)}
    text = json.dumps(report, indent=2, default=float)
    (root / "e0_report.json").write_text(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
