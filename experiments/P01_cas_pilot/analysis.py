"""
P01 analysis: applies the pre-registered decision rules (prereg.md) to the nine
evaluation.json files and training logs. Prints a report and writes
p01_report.json next to the runs.

Usage:  uv run python experiments/P01_cas_pilot/analysis.py D:/haplight-data/runs/server/P01
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ARMS = ["cas_c6", "cas_c25", "none"]
C_OF = {"cas_c6": 6.0, "cas_c25": 25.0}
ETA = "0.6"
MPE_ATT = 0.02  # configs/default.yaml evaluation.mpe_att_relative (checked below)


def load_runs(root: Path) -> pd.DataFrame:
    rows = []
    for arm in ARMS:
        for run in sorted((root / arm).glob("s1_seed*")):
            meta = json.loads((run / "metadata.json").read_text())
            ev = json.loads((run / "evaluation.json").read_text())
            log = pd.read_csv(run / "train_log.csv")
            rows.append({"arm": arm, "seed": meta["seed"], "run": run, "eval": ev, "log": log, "meta": meta})
    return pd.DataFrame(rows)


def bca(x: np.ndarray) -> tuple[float, float]:
    res = stats.bootstrap((x,), np.median, confidence_level=0.95, method="BCa", n_resamples=9999,
                          random_state=np.random.default_rng(0))
    return float(res.confidence_interval.low), float(res.confidence_interval.high)


def main(root: Path) -> int:
    runs = load_runs(root)
    assert len(runs) == 9, f"expected 9 runs, found {len(runs)}"
    report: dict = {"arms": {}}
    for arm, g in runs.groupby("arm"):
        diffs, per_seed, rl_grid, gh_grid, gh_att = [], {}, 0, 0, []
        for _, r in g.iterrows():
            raw = r["eval"]["raw"][ETA]
            rl = np.array(raw["HAPLight-RL"]["att"])
            gh = np.array(raw["GreedyHAP"]["att"])
            d = gh - rl  # positive = RL better (lower ATT)
            diffs.append(d)
            per_seed[int(r["seed"])] = float(np.median(d))
            rl_grid += int(sum(raw["HAPLight-RL"]["gridlock"]))
            gh_grid += int(sum(raw["GreedyHAP"]["gridlock"]))
            gh_att.append(gh)
        d_all = np.concatenate(diffs)
        lo, hi = bca(d_all)
        log_last = pd.concat([r["log"].tail(5) for _, r in g.iterrows()])
        report["arms"][arm] = {
            "pooled_median_att_diff": float(np.median(d_all)), "bca95": [lo, hi], "n_pairs": len(d_all),
            "per_seed_median_att_diff": per_seed,
            "seeds_positive": int(sum(v > 0 for v in per_seed.values())),
            "gridlock_rl": rl_grid, "gridlock_greedy": gh_grid,
            "greedy_median_att": float(np.median(np.concatenate(gh_att))),
            "rl_median_aql": float(np.median(np.concatenate(
                [r["eval"]["raw"][ETA]["HAPLight-RL"]["aql"] for _, r in g.iterrows()]))),
            "cas_singleton_rate_last5": float(log_last["cas_singleton_rate"].mean())
            if "cas_singleton_rate" in log_last else None,
        }

    a = report["arms"]
    # Rule 1: operating point among the CAS arms.
    eligible = [k for k in C_OF if a[k]["gridlock_rl"] <= a[k]["gridlock_greedy"]]
    mpe = MPE_ATT * a["cas_c6"]["greedy_median_att"]
    if not eligible:
        chosen, why = None, "no CAS arm has gridlock <= GreedyHAP"
    elif len(eligible) == 1:
        chosen, why = eligible[0], "only arm meeting the gridlock condition"
    else:
        d6, d25 = a["cas_c6"]["pooled_median_att_diff"], a["cas_c25"]["pooled_median_att_diff"]
        if abs(d6 - d25) < mpe:
            chosen, why = "cas_c6", f"arms within MPE ({abs(d6 - d25):.2f} < {mpe:.2f} s): smaller C"
        else:
            chosen = "cas_c6" if d6 > d25 else "cas_c25"
            why = "larger pooled median ATT improvement"
    report["rule1_operating_point"] = {"chosen": chosen, "C": C_OF.get(chosen), "reason": why,
                                       "mpe_seconds": mpe}
    # Rule 2: gate.
    if chosen is None:
        gate, gwhy = False, why
    else:
        c = a[chosen]
        gate = c["pooled_median_att_diff"] > 0 and c["seeds_positive"] >= 2
        gwhy = (f"pooled median {c['pooled_median_att_diff']:+.2f} s, "
                f"{c['seeds_positive']}/3 seeds positive")
    report["rule2_gate_pilot_beats_greedy"] = {"pass": bool(gate), "detail": gwhy}
    # Rule 3: H4 preview (descriptive).
    if chosen is not None:
        report["rule3_h4_preview"] = {
            "cas_minus_none_pooled_median_att_diff": a[chosen]["pooled_median_att_diff"]
            - a["none"]["pooled_median_att_diff"],
            "gridlock_cas": a[chosen]["gridlock_rl"], "gridlock_none": a["none"]["gridlock_rl"],
        }

    print(json.dumps(report, indent=2, default=str))
    (root / "p01_report.json").write_text(json.dumps(report, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    import yaml

    cfg = yaml.safe_load((Path(__file__).resolve().parents[2] / "configs" / "default.yaml").read_text())
    assert cfg["evaluation"]["mpe_att_relative"] == MPE_ATT, "MPE changed in the config; update analysis"
    raise SystemExit(main(Path(sys.argv[1])))
