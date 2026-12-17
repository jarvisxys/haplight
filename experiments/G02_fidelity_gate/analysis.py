"""
G02 fidelity gate: apply rules 1-3 of prereg.md.

Input is a manifest (JSON) naming, per RESCO map, the evaluate_policy.py output
(run with --tripinfo-delay on the held-out files) and each learned method's
train_log.csv:

  {"grid4x4": {"evaluation": ".../evaluation.json",
               "train_logs": {"MPLight": ".../train_log.csv", ...}},
   "arterial4x4": {...}}

Paths are relative to the manifest's folder unless absolute; globs must match one file. Constants come
from gate.json. Writes gate.csv (one row per method and map) and gate.md
into --out, and prints the table.

  uv run python experiments/G02_fidelity_gate/analysis.py manifest.json --out <dir>
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent


def stranded(m: dict, a: dict, k: int, min_tp_fraction: float | None) -> bool:
    """The method completed fewer than min_tp_fraction of the anchor's trips on file k:
    demand got into the network but stayed there (delay over completed trips then
    hides it; neither deadlock nor unserved demand need fire)."""
    return min_tp_fraction is not None and m["tp"][k] < min_tp_fraction * a["tp"][k]


def file_ratios(raw: dict, method: str, anchor: str, delay_key: str,
                min_tp_fraction: float | None = None) -> tuple[list[float], list[int]]:
    """Per evaluation file (index into the seed lists): delay ratio of `method`
    to `anchor`. +inf where the method ends in deadlock, is stranded (throughput
    below min_tp_fraction of the anchor's on that file), or leaves demand unserved
    on a file where the anchor serves all of it. Files where the anchor deadlocks
    are dropped (their indices returned). Files where the anchor itself leaves
    demand unserved are kept: on an oversaturated map (RESCO arterial4x4) every
    controller does, and the throughput condition compares the methods there."""
    m, a = raw[method], raw[anchor]
    ratios, dropped = [], []
    for k in range(len(a[delay_key])):
        if a["deadlock"][k]:
            dropped.append(k)
            continue
        unserved_worse = m["unserved_demand"][k] and not a["unserved_demand"][k]
        if m["deadlock"][k] or unserved_worse or stranded(m, a, k, min_tp_fraction):
            ratios.append(math.inf)
        else:
            ratios.append(m[delay_key][k] / a[delay_key][k])
    return ratios, dropped


def learning_check(log: pd.DataFrame, first: int, last: int, exempt_fraction: float | None) -> dict:
    """Rule 1. Returns means, the pass flag and, for Com-MP, the actor fraction
    and whether the exemption applied."""
    ret = log.sort_values("iteration")["mean_return"].to_numpy(dtype=float)
    out = {"n_iters": len(ret), "first_mean": float("nan"), "last_mean": float("nan"),
           "learning_pass": False, "actor_fraction": float("nan"), "exempt": False}
    if "actor_fraction" in log:
        out["actor_fraction"] = float(log["actor_fraction"].mean())
    if exempt_fraction is not None and out["actor_fraction"] < exempt_fraction:
        out["exempt"] = True
    if len(ret) >= first + last:
        out["first_mean"] = float(ret[:first].mean())
        out["last_mean"] = float(ret[-last:].mean())
        out["learning_pass"] = out["last_mean"] > out["first_mean"]
    out["learning_pass"] = bool(out["learning_pass"] or out["exempt"])
    return out


def gate(manifest: dict, base: Path, params: dict) -> pd.DataFrame:
    rows = []
    anchor, dkey, tol = params["anchor"], params["delay_key"], float(params["ratio_tolerance"])
    for map_name, spec in manifest.items():
        ev = json.loads(_path(base, spec["evaluation"]).read_text())
        if len(ev["etas"]) != 1:
            raise ValueError(f"{map_name}: the gate evaluates one eta, got {ev['etas']}")
        raw = ev["raw"][str(ev["etas"][0])]
        if dkey not in raw[anchor]:
            raise ValueError(f"{map_name}: no {dkey!r}; run evaluate_policy with --tripinfo-delay")
        for method, r_pub in params["r_pub"][map_name].items():
            row = {"map": map_name, "method": method, "r_pub": r_pub}
            if method not in raw:
                row.update({"status": "not evaluated", "gate_pass": False})
                rows.append(row)
                continue
            frac = params.get("min_tp_fraction")
            ratios, dropped = file_ratios(raw, method, anchor, dkey, frac)
            r = float(np.median(ratios)) if ratios else float("nan")
            row.update({
                "r": r, "ranking_pass": bool(r <= r_pub + tol), "n_files": len(ratios),
                "anchor_dropped": len(dropped),
                "deadlock": int(sum(raw[method]["deadlock"])),
                "unserved": int(sum(raw[method]["unserved_demand"])),
                "anchor_unserved": int(sum(raw[anchor]["unserved_demand"])),
                "stranded": int(sum(stranded(raw[method], raw[anchor], k, frac)
                                    for k in range(len(raw[anchor]["tp"])))),
                "in_network_end_median": float(np.median(raw[method]["in_network_end"])),
                "tp_median": float(np.median(raw[method]["tp"])),
                "anchor_tp_median": float(np.median(raw[anchor]["tp"])),
            })
            log_path = spec.get("train_logs", {}).get(method)
            if log_path is None:
                row.update({"status": "no train log", "learning_pass": False})
            else:
                exempt = params["com_mp_exempt_actor_fraction"] if method == "Com-MP" else None
                row.update(learning_check(pd.read_csv(_path(base, log_path)), params["learning_first_iters"],
                                          params["learning_last_iters"], exempt))
                row["status"] = "ok"
            row["gate_pass"] = bool(row.get("ranking_pass") and row.get("learning_pass"))
            rows.append(row)
    df = pd.DataFrame(rows)
    # Rule 3: a method passes only if it passes on every map in the manifest.
    df["passes_all_maps"] = df.groupby("method")["gate_pass"].transform("all")
    return df


def _path(base: Path, p: str) -> Path:
    """Relative to the manifest's folder unless absolute; a glob must match exactly one file
    (make_jobs.py writes globs over the trainers' timestamped run folders)."""
    q = Path(p)
    q = q if q.is_absolute() else base / q
    if "*" not in str(q):
        return q
    hits = sorted(Path(q.anchor).glob(str(q.relative_to(q.anchor)).replace("\\", "/")))
    if len(hits) != 1:
        raise FileNotFoundError(f"{p}: expected one match, found {len(hits)}")
    return hits[0]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("manifest")
    ap.add_argument("--params", default=str(HERE / "gate.json"))
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    mpath = Path(args.manifest)
    params = json.loads(Path(args.params).read_text(encoding="utf-8"))
    df = gate(json.loads(mpath.read_text(encoding="utf-8")), mpath.parent, params)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / "gate.csv", index=False)
    (out / "gate.md").write_text("```\n" + df.to_string(index=False, float_format=lambda v: f"{v:.3f}") + "\n```\n",
                                encoding="utf-8")
    print(df.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
