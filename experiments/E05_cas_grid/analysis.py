"""
E5a analysis: applies the pre-registered operating-point rule (prereg.md) to the
42 evaluation.json files and writes e05_report.json next to the runs.

Usage:  uv run python experiments/E05_cas_grid/analysis.py D:/haplight-data/runs/server/E05
Re-check at the E1 budget (prereg amendment 2): the chosen arm and its neighbours, with
the confirmation rule (--keep): the kept arm stays unless it is not eligible or another
re-checked arm's score beats it by more than the MPE; then the best-scoring eligible arm.
        ... analysis.py D:/haplight-data/runs/server/E05k --arms cas_c3 cas_c6 cas_c12 --keep cas_c6
Layout: <root>/<arm>/<s1|s2>_seed*/evaluation.json, arm in cas_c0 ... cas_c50, none.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import yaml
from scipy import stats

ROOT = Path(__file__).resolve().parents[2]
C_OF = {"cas_c0": 0.0, "cas_c3": 3.0, "cas_c6": 6.0, "cas_c12": 12.0, "cas_c25": 25.0, "cas_c50": 50.0}
ARMS = [*C_OF, "none"]
SCENARIOS = ["s1", "s2"]
ETAS = ["0.0", "0.6"]
N_SEEDS = 3
GRIDLOCK_SLACK = 3   # rule 1: lower baseline count + 5 % of 60


def bca(x: np.ndarray) -> list[float]:
    if np.all(x == x[0]):
        return [float(x[0]), float(x[0])]
    res = stats.bootstrap((x,), np.median, confidence_level=0.95, method="BCa", n_resamples=9999,
                          random_state=np.random.default_rng(0))
    return [float(res.confidence_interval.low), float(res.confidence_interval.high)]


def load(root: Path, arms: list[str]) -> dict:
    ev = {}
    for arm in arms:
        for sc in SCENARIOS:
            runs = sorted((root / arm).glob(f"{sc}_seed*/evaluation.json"))
            assert len(runs) == N_SEEDS, f"{arm}/{sc}: expected {N_SEEDS} runs, found {len(runs)}"
            ev[(arm, sc)] = [json.loads(p.read_text()) for p in runs]
    return ev


def cell(evals: list[dict], eta: str) -> dict:
    get = lambda c, k: np.concatenate([np.asarray(e["raw"][eta][c][k], dtype=float) for e in evals])
    rl, ft, gh = get("HAPLight-RL", "att"), get("FixedTime", "att"), get("GreedyHAP", "att")
    ref_name = "FixedTime" if np.median(ft) <= np.median(gh) else "GreedyHAP"
    ref = ft if ref_name == "FixedTime" else gh
    d_ft, d_gh, d_ref = ft - rl, gh - rl, ref - rl
    return {
        "n_pairs": len(rl), "rl_median_att": float(np.median(rl)),
        "ft_median_att": float(np.median(ft)), "gh_median_att": float(np.median(gh)),
        "delta_ft": float(np.median(d_ft)), "delta_ft_bca95": bca(d_ft),
        "delta_gh": float(np.median(d_gh)), "delta_gh_bca95": bca(d_gh),
        "reference": ref_name, "delta_ref": float(np.median(d_ref)),
        "ref_median_att": float(np.median(ref)),
        "gridlock_rl": int(get("HAPLight-RL", "gridlock").sum()),
        "gridlock_gh": int(get("GreedyHAP", "gridlock").sum()),
        "gridlock_ft": int(get("FixedTime", "gridlock").sum()),
        "rl_median_aql": float(np.median(get("HAPLight-RL", "aql"))),
        "ft_median_aql": float(np.median(get("FixedTime", "aql"))),
        "gh_median_aql": float(np.median(get("GreedyHAP", "aql"))),
        # Reported only, not used by the rule (prereg amendment, decision 0014).
        **{f"{k}_{tag}": _count(evals, eta, c, k) for k in ("deadlock", "unserved_demand")
           for tag, c in (("rl", "HAPLight-RL"), ("gh", "GreedyHAP"), ("ft", "FixedTime"))},
    }


def _count(evals: list[dict], eta: str, ctrl: str, key: str) -> int | None:
    """Episodes flagged `key` (decision-0014 end state); None for runs made before it existed."""
    if any(key not in e["raw"][eta][ctrl] for e in evals):
        return None
    return int(sum(np.sum(e["raw"][eta][ctrl][key]) for e in evals))


def main(root: Path, arm_list: list[str] = ARMS, keep: str | None = None,
         report_name: str = "e05_report.json") -> int:
    cfg = yaml.safe_load((ROOT / "configs" / "default.yaml").read_text())
    mpe_rel = cfg["evaluation"]["mpe_att_relative"]
    ev = load(root, arm_list)
    arms = {}
    for arm in arm_list:
        cells = {f"{sc}_eta{eta}": cell(ev[(arm, sc)], eta) for sc in SCENARIOS for eta in ETAS}
        safe = all(c["gridlock_rl"] <= min(c["gridlock_gh"], c["gridlock_ft"]) + GRIDLOCK_SLACK
                   for c in cells.values())
        arms[arm] = {"C": C_OF.get(arm), "cells": cells,
                     "score": min(c["delta_ref"] for c in cells.values()),
                     "gridlock_total": sum(c["gridlock_rl"] for c in cells.values()),
                     "eligible": arm in C_OF and safe}

    mpe = mpe_rel * min(c["ref_median_att"] for a in arms.values() for c in a["cells"].values())
    eligible = [a for a in C_OF if a in arms and arms[a]["eligible"]]
    if keep is not None:
        others = [a for a in eligible if a != keep]
        best_other = max(others, key=lambda a: arms[a]["score"]) if others else None
        if arms[keep]["eligible"] and (best_other is None
                                       or arms[best_other]["score"] - arms[keep]["score"] <= mpe):
            chosen = keep
            why = f"re-check: {keep} eligible and no re-checked arm beats it by more than MPE {mpe:.2f} s"
        elif eligible:
            chosen = max(eligible, key=lambda a: arms[a]["score"])
            why = f"re-check: {keep} not confirmed; best-scoring eligible arm (MPE {mpe:.2f} s)"
        else:
            chosen = min((a for a in C_OF if a in arms), key=lambda a: (arms[a]["gridlock_total"], -arms[a]["score"]))
            why = "re-check: no arm eligible: fewest gridlocks (rule 4: decision record before E1)"
    elif eligible:
        best = max(arms[a]["score"] for a in eligible)
        tied = [a for a in eligible if best - arms[a]["score"] < mpe]
        chosen = min(tied, key=lambda a: C_OF[a])
        why = f"eligible {eligible}; best score {best:+.2f} s; tied within MPE {mpe:.2f} s: {tied}; smallest C"
    else:
        chosen = min((a for a in C_OF if a in arms), key=lambda a: (arms[a]["gridlock_total"], -arms[a]["score"]))
        why = "no CAS arm eligible: fewest gridlocks, score as tie-break (rule 4: decision record before E1)"
    report = {
        "mpe_seconds": mpe, "arms": arms,
        "operating_point": {"arm": chosen, "C": C_OF[chosen], "reason": why,
                            "score": arms[chosen]["score"],
                            "beats_both_classical_in_every_cell": arms[chosen]["score"] > 0,
                            "rule4_no_eligible_arm": not eligible},
    }
    (root / report_name).write_text(json.dumps(report, indent=2))
    print(f"{'arm':>8} {'score':>7} {'elig':>5} " + " ".join(f"{k:>22}" for k in next(iter(arms.values()))["cells"]))
    for arm, a in arms.items():
        row = " ".join(f"{c['delta_ft']:+6.1f}/{c['delta_gh']:+6.1f} g{c['gridlock_rl']:>2}"
                       f"({c['gridlock_ft']},{c['gridlock_gh']})" for c in a["cells"].values())
        print(f"{arm:>8} {a['score']:+7.2f} {a['eligible']!s:>5} {row}")
    print("(cells: dFT/dGH seconds, g RL gridlocks (FT, GH) of 60)")
    print("deadlock / unserved RL (FT, GH) per cell, reported only (decision 0014):")
    for arm, a in arms.items():
        print(f"{arm:>8} " + " ".join(f"d{c['deadlock_rl']}({c['deadlock_ft']},{c['deadlock_gh']}) "
                                      f"u{c['unserved_demand_rl']}({c['unserved_demand_ft']},{c['unserved_demand_gh']})"
                                      for c in a["cells"].values()))
    print(json.dumps(report["operating_point"], indent=2))
    return 0


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--arms", nargs="+", choices=ARMS, default=ARMS)
    ap.add_argument("--keep", choices=list(C_OF), help="re-check mode: the arm chosen at 40 iterations")
    ap.add_argument("--report-name", default="e05_report.json")
    a = ap.parse_args()
    if a.keep and a.keep not in a.arms:
        ap.error("--keep must be one of --arms")
    raise SystemExit(main(a.root, a.arms, a.keep, a.report_name))
