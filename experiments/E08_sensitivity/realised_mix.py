"""Realised class mix of SUMO route files: vTypeDistribution probabilities weighted by each
flow's vehicles (vehsPerHour x duration). Usage: realised_mix.py <file.rou.xml> ..."""
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
for path in sys.argv[1:]:
    root = ET.parse(path).getroot()
    dist = {}
    for d in root.iter("vTypeDistribution"):
        dist[d.get("id")] = {v.get("id"): float(v.get("probability")) for v in d.iter("vType")}
    tot = defaultdict(float); W = 0.0
    for f in root.iter("flow"):
        w = float(f.get("vehsPerHour")) * (float(f.get("end")) - float(f.get("begin")))
        for vid, p in dist[f.get("type")].items():
            cls = re.sub(r"_od\d+$", "", vid).replace("fleet_", "")
            tot[cls] += w * p
        W += w
    print(path, {k: round(v / W, 4) for k, v in sorted(tot.items())})
