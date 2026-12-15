"""
G01 analysis: applies the rule in prereg.md to episodes.csv from
scripts/reward_gate.py and writes g01_report.json beside it.

  uv run python experiments/G01_reward_gate/analysis.py results/G01/episodes.csv
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr

PASS_RHO = 0.9
CANDIDATES = ["total_queue", "total_queue_unique"]
CURRENT = "total_queue"
TP_SPREAD = 0.01


def _rho(a, b) -> float:
    r = spearmanr(a, b).correlation
    return float(r) if np.isfinite(r) else float("nan")


def analyse(df: pd.DataFrame) -> dict:
    forms = sorted(c[4:] for c in df.columns if c.startswith("ret_"))
    cells = {}
    for (sc, eta), g in df.groupby(["scenario", "eta"]):
        mean = g.groupby("controller").mean(numeric_only=True)
        tp_spread = float((mean["tp"].max() - mean["tp"].min()) / mean["tp"].mean())
        cell = {
            "n_controllers": len(mean),
            "n_seeds": int(g["seed"].nunique()),
            "gridlocks": {k: int(v) for k, v in g.groupby("controller")["gridlock"].sum().items()},
            "mean": mean[["att", "aql", "aql_veh", "tp"] + [f"ret_{f}" for f in forms]]
            .round(4).to_dict(orient="index"),
            "tp_spread": tp_spread,
            "rho_negaql_vs_negatt": _rho(-mean["aql"], -mean["att"]),
            "queue_ratio_old_to_unique": float(
                (g["ret_total_queue"] / g["ret_total_queue_unique"]).median()
            ),
            "forms": {},
        }
        for f in forms:
            r = mean[f"ret_{f}"]
            cell["forms"][f] = {
                "rho_aql": _rho(r, -mean["aql"]),
                "rho_att": _rho(r, -mean["att"]),
                "rho_aql_veh": _rho(r, -mean["aql_veh"]),
                "rho_tp": _rho(r, mean["tp"]) if tp_spread >= TP_SPREAD else None,
            }
        cells[f"{sc}/eta={eta:g}"] = cell

    summary = {}
    for f in forms:
        rhos = [c["forms"][f]["rho_aql"] for c in cells.values()]
        summary[f] = {"min_rho_aql": float(np.nanmin(rhos)),
                      "passes": bool(all(np.isfinite(rhos)) and min(rhos) >= PASS_RHO)}

    if summary[CURRENT]["passes"]:
        outcome, form = "rule 2: keep total_queue; E5 stands", CURRENT
    elif summary["total_queue_unique"]["passes"]:
        outcome, form = "rule 3: switch to total_queue_unique; re-run E5 before E1", "total_queue_unique"
    else:
        best = max(CANDIDATES, key=lambda f: summary[f]["min_rho_aql"])
        outcome, form = f"rule 4: no candidate passes; refer to author (best {best})", None
    return {"cells": cells, "summary": summary, "outcome": outcome, "reward_form": form}


def main() -> int:
    path = Path(sys.argv[1])
    df = pd.read_csv(path)
    rep = analyse(df)
    out = path.with_name("g01_report.json")
    out.write_text(json.dumps(rep, indent=2))
    for name, c in rep["cells"].items():
        print(f"\n== {name}  (seeds {c['n_seeds']}, rho(-AQL,-ATT) {c['rho_negaql_vs_negatt']:+.3f}, "
              f"old/unique queue {c['queue_ratio_old_to_unique']:.3f}, tp spread {100*c['tp_spread']:.1f}%)")
        print(f"{'form':<22}{'rho AQL':>9}{'rho ATT':>9}{'rho AQLveh':>11}{'rho TP':>8}")
        for f, r in c["forms"].items():
            tp = "   -" if r["rho_tp"] is None else f"{r['rho_tp']:+.3f}"
            print(f"{f:<22}{r['rho_aql']:+9.3f}{r['rho_att']:+9.3f}{r['rho_aql_veh']:+11.3f}{tp:>8}")
        print("gridlocks:", {k: v for k, v in c["gridlocks"].items() if v})
    print("\nsummary:", json.dumps(rep["summary"]))
    print("OUTCOME:", rep["outcome"])
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
