"""Stress variants that are not demand changes (plan: "a lane-closure incident").

The incident is a broken-down car stopped in the kerb lane (SUMO lane 0) of one
signal-to-signal link, `cfg["stress"]["incident"]["dist_from_stopline_m"]` upstream of
the downstream stop line, from `start_s` for `duration_s`. Traffic can pass it in the
other lanes and merge back, so it cuts the link's capacity without blocking it outright.

Which link is fixed by a rule on the network and the route file only (no simulation
output): `incident_edge` below, with routes from SUMO's own router on the empty network
(HAPLightEnv passes `traci.simulation.findRoute` at reset). Length-shortest paths are not
used: on the grid they differ from SUMO's routes for 10 of 16 OD pairs (tie-breaking
among equal-length paths), which would move the demand onto the boundary links.
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Callable, Dict, Iterable, Sequence

INCIDENT_PREFIX = "incident"          # vehicle id prefix; excluded from trips and counts
INCIDENT_VTYPE = "car_od_incident"    # classed as "car" by HAPLightEnv._class_of_vtype

FindRoute = Callable[[str, str], Sequence[str]]


def scheduled_flow_per_edge(rou_file: str | Path, find_route: FindRoute) -> Dict[str, float]:
    """Vehicles scheduled through each edge over the episode: every <flow> adds
    vehsPerHour x (end - begin) / 3600 to each edge of find_route(from, to)."""
    out: Dict[str, float] = {}
    cache: Dict[tuple, Sequence[str]] = {}
    for fl in ET.parse(str(rou_file)).getroot().iter("flow"):
        if "vehsPerHour" not in fl.attrib:
            raise ValueError(f"flow {fl.get('id')}: only vehsPerHour flows are supported")
        n = float(fl.get("vehsPerHour")) * (float(fl.get("end")) - float(fl.get("begin"))) / 3600.0
        od = (fl.get("from"), fl.get("to"))
        if od not in cache:
            cache[od] = list(find_route(*od))
            if not cache[od]:
                raise ValueError(f"flow {fl.get('id')}: no route {od[0]} -> {od[1]}")
        for e in cache[od]:
            out[e] = out.get(e, 0.0) + n
    return out


def pick_edge(candidates: Iterable[str], flow: Dict[str, float], node_inflow: Dict[str, float]) -> str:
    """Most scheduled vehicles; ties (symmetric demand on S1/S2) to the edge whose
    downstream junction receives the most scheduled vehicles; then the smallest id."""
    cands = list(candidates)
    if not cands:
        raise ValueError("no signal-to-signal edge")
    return min(cands, key=lambda e: (-round(flow.get(e, 0.0), 6), -round(node_inflow.get(e, 0.0), 6), e))


def incident_edge(net_file: str | Path, rou_file: str | Path, find_route: FindRoute) -> str:
    """The signal-to-signal edge (both end nodes signalised) chosen by `pick_edge`."""
    import sumolib

    net = sumolib.net.readNet(str(net_file))
    flow = scheduled_flow_per_edge(rou_file, find_route)
    cands = [e for e in net.getEdges()
             if e.getFromNode().getType() == "traffic_light" and e.getToNode().getType() == "traffic_light"]
    node_inflow = {e.getID(): sum(flow.get(x.getID(), 0.0) for x in e.getToNode().getIncoming())
                   for e in cands}
    return pick_edge([e.getID() for e in cands], flow, node_inflow)


def sumocfg_files(sumocfg: str | Path) -> tuple[Path, Path]:
    """(net file, first route file) named in a .sumocfg, resolved against its folder."""
    root = ET.parse(str(sumocfg)).getroot()
    base = Path(sumocfg).parent
    net = root.find("input/net-file").get("value")
    rou = root.find("input/route-files").get("value").split(",")[0].strip()
    return base / net, base / rou
