"""Realised class mix of SUMO route files: vTypeDistribution probabilities weighted by each
flow's vehicles (vehsPerHour x duration).

    uv run python experiments/E08_sensitivity/realised_mix.py <file.rou.xml> ...
"""
from __future__ import annotations

import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict


def mix(path: str) -> dict:
    root = ET.parse(path).getroot()
    dist = {d.get("id"): {v.get("id"): float(v.get("probability")) for v in d.iter("vType")}
            for d in root.iter("vTypeDistribution")}
    tot, w_all = defaultdict(float), 0.0
    for f in root.iter("flow"):
        w = float(f.get("vehsPerHour")) * (float(f.get("end")) - float(f.get("begin")))
        for vid, p in dist[f.get("type")].items():
            tot[re.sub(r"_od\d+$", "", vid)] += w * p
        w_all += w
    return {k: round(v / w_all, 4) for k, v in sorted(tot.items())}


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(p, mix(p))
