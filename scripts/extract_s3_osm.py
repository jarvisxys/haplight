"""
S3 (Old Madras Road corridor): extract the geometry the network builder needs
from OpenStreetMap, for the junctions listed in
cfg["scenarios"]["s3_omr"]["junctions"] (decision 0010).

For every junction (one or more OSM signal nodes, the carriageways of a divided
road): the centroid, the arterial's lanes per direction (from the OMR ways),
and each cross arm: its bearing, name, highway class, OSM lanes tag and
whether it is one-way. Ways running within `parallel_tolerance_deg` of the
arterial axis (OMR itself, service roads, ramps) are not cross arms.

Writes nets/omr4/osm_extract.json (committed: provenance for the S3 build;
OSM data (c) OpenStreetMap contributors, ODbL). Needs network access to the
public Overpass API. Run again only to refresh the extract.

  uv run python -m scripts.extract_s3_osm
"""
from __future__ import annotations

import argparse
import json
import math
import time
import urllib.parse
import urllib.request
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
REACH_M = 60.0  # how far along a way to look when measuring its bearing


def overpass(query: str, tries: int = 8) -> dict:
    wait = 20
    for t in range(tries):
        url = OVERPASS[t % len(OVERPASS)]
        data = urllib.parse.urlencode({"data": query}).encode()
        req = urllib.request.Request(url, data=data, headers={"User-Agent": "haplight-research-client"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                body = r.read()
            if body.lstrip().startswith(b"{"):
                return json.loads(body)
        except OSError:
            pass
        time.sleep(wait)
        wait = min(wait * 2, 300)
    raise RuntimeError("Overpass API unavailable")


def local_xy(p, o):
    """Equirectangular metres from origin o (lat, lon); fine over a few km."""
    return ((p[1] - o[1]) * 111320.0 * math.cos(math.radians(o[0])), (p[0] - o[0]) * 110574.0)


def bearing(dx: float, dy: float) -> float:
    return (math.degrees(math.atan2(dx, dy)) + 360.0) % 360.0


def ang_diff(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def extract(cfg: dict) -> dict:
    s3 = cfg["scenarios"]["s3_omr"]
    junctions = s3["junctions"]
    ids = [n for j in junctions for n in j["osm_nodes"]]
    q = f"[out:json][timeout:120];node(id:{','.join(map(str, ids))});way(bn)[\"highway\"];out body geom;"
    data = overpass(q)
    ways = data["elements"]
    coord = {}
    for w in ways:
        for n, g in zip(w["nodes"], w["geometry"]):
            coord[n] = (g["lat"], g["lon"])

    out = []
    for j in junctions:
        pts = [coord[n] for n in j["osm_nodes"]]
        c = (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))
        arterial_lanes, raw_arms = [], []
        for w in ways:
            hits = [k for k, n in enumerate(w["nodes"]) if n in j["osm_nodes"]]
            if not hits:
                continue
            tags = w.get("tags", {})
            is_arterial = tags.get("name") == s3["arterial_name"]
            if is_arterial and tags.get("lanes"):
                arterial_lanes.append(int(tags["lanes"]) if tags.get("oneway") == "yes"
                                      else max(1, int(tags["lanes"]) // 2))
            for k in hits:
                for step in (1, -1):
                    i, acc = k, 0.0
                    while 0 <= i + step < len(w["nodes"]) and acc < REACH_M:
                        acc += math.dist(local_xy(coord[w["nodes"][i]], c), local_xy(coord[w["nodes"][i + step]], c))
                        i += step
                    if i == k:
                        continue
                    x, y = local_xy(coord[w["nodes"][i]], c)
                    oneway = tags.get("oneway") in ("yes", "-1")
                    raw_arms.append({
                        "way": w["id"], "name": tags.get("name"), "highway": tags.get("highway"),
                        "lanes_tag": tags.get("lanes"), "arterial": is_arterial,
                        "flow": "two-way" if not oneway else ("out" if step == 1 else "in"),
                        "bearing": round(bearing(x, y), 1),
                    })
        out.append({"name": j["name"], "osm_nodes": j["osm_nodes"],
                    "lat": c[0], "lon": c[1], "arterial_lanes_osm": arterial_lanes, "raw_arms": raw_arms})

    # arterial axis at each junction: towards the next junction (previous for the last)
    origin = (out[0]["lat"], out[0]["lon"])
    for k, j in enumerate(out):
        j["x"], j["y"] = local_xy((j["lat"], j["lon"]), origin)
    for k, j in enumerate(out):
        a, b = (j, out[k + 1]) if k + 1 < len(out) else (out[k - 1], j)
        axis = bearing(b["x"] - a["x"], b["y"] - a["y"])
        j["axis_bearing"] = round(axis, 1)
        cross = []
        for arm in j["raw_arms"]:
            if arm["arterial"] or ang_diff(arm["bearing"], axis) < s3["parallel_tolerance_deg"] \
                    or ang_diff(arm["bearing"], axis + 180.0) < s3["parallel_tolerance_deg"]:
                continue
            if arm["flow"] != "two-way":
                continue  # one-way slips are not cross streets in this abstraction
            for c_arm in cross:
                if ang_diff(c_arm["bearing"], arm["bearing"]) < s3["arm_cluster_deg"]:
                    break
            else:
                cross.append({k2: arm[k2] for k2 in ("name", "highway", "lanes_tag", "bearing", "way")})
        j["cross_arms"] = cross
    for k in range(len(out) - 1):
        out[k]["gap_to_next_m"] = round(math.dist((out[k]["x"], out[k]["y"]), (out[k + 1]["x"], out[k + 1]["y"])), 1)
    return {"source": "OpenStreetMap via Overpass API (c) OpenStreetMap contributors, ODbL",
            "osm_base": data.get("osm3s", {}).get("timestamp_osm_base"),
            "junctions": out}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", default="configs/default.yaml")
    ap.add_argument("--out", default="nets/omr4/osm_extract.json")
    args = ap.parse_args()
    cfg = yaml.safe_load((ROOT / args.config).read_text())
    ext = extract(cfg)
    out = ROOT / args.out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(ext, indent=1))
    for j in ext["junctions"]:
        arms = ", ".join(f"{a['name']} @{a['bearing']:.0f}" for a in j["cross_arms"])
        print(f"{j['name']:20} axis {j['axis_bearing']:5.0f}  OMR lanes {j['arterial_lanes_osm']}  "
              f"gap {j.get('gap_to_next_m', '-')}  cross: {arms}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
