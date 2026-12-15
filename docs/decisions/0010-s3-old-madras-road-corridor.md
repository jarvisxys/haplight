# 0010 — S3 is the 4-signal Old Madras Road corridor from OSM, not the plan's 5 nodes

Date: 2026-12-15. Status: built (`nets/omr4`), demand calibration running. Review point for
the author: the plan named 5 signals; S3 now has 4.

## Finding

The plan (Sec. "Scenarios", S3) lists 5 "verified Old Madras Road signals": `416419153`,
`cluster_11165270540_…`, `442438288`, `343459489`, `1837297484`. OSM tags (Overpass, base
2026-12-15) show that only the last two are on Old Madras Road (NH75):

| Plan node | Roads at the junction in OSM |
|---|---|
| 416419153 | 7th Main Road |
| cluster_11165270540_… | Banaswadi Main Road × Horamavu Main Road |
| 442438288 | Horamavu Road × Old Santhe Road × Thambuchettypalya Main Road |
| 343459489 | Old Madras Road × Ramamurthinagar Main Road |
| 1837297484 | Old Madras Road × Devasandra Main Road |

The list came from the v2 OSM extract, where the nodes were valid traffic lights. "Old
Madras Road" was a wrong label, not a property of the data.

## Decision

The plan's intent is an Old Madras Road arterial corridor with real geometry and abstracted
topology. Searching OSM for signal nodes within 40 m of OMR/NH75 ways (12.94–13.08 N,
77.56–77.80 E) finds exactly 4 signalised OMR junctions. All lie east of the
grade-separated Tin Factory interchange, whose nearby signals are on the Outer Ring Road.
S3 is these 4, west to east:

| Node | Junction | Cross street(s) | Form | Gap to next |
|---|---|---|---|---|
| n0 | Ramamurthy Nagar | Ramamurthinagar Main Road | T | 1230 m |
| n1 | Devasandra | Devasandra Main Road | T | 1345 m |
| n2 | Thambuchettypalya | Thambuchettypalya Main Road | 4-arm | 505 m |
| n3 | KR Puram | Ayyappa Nagar – Battarahalli Road | 4-arm | — |

## How it is built

- `scripts/extract_s3_osm.py` queries OSM for the junction nodes in
  `scenarios.s3_omr.junctions` and writes `nets/omr4/osm_extract.json` (committed). It
  contains the centroids, the OMR lanes per carriageway (2 at every junction), and each
  cross arm's bearing, name and lanes tag. One-way slips and ways within 30° of the
  arterial axis (OMR itself, the Madehalli service roads at KR Puram) are not cross arms.
- `scripts/build_nets.py --scenario s3` builds the network from that file:
  - Signal nodes sit at their real (equirectangular) positions, so the spacing is real
    (straight-line).
  - Arterial edges have 2 lanes per direction. Untagged cross streets get 1 lane per
    direction (netconvert's OSM default for these road types).
  - Stubs are 400 m (arterial ends) and 300 m (cross arms).
- **Signal phasing is approach-wise** (`--tls.layout incoming`): each arm gets its own
  green, giving 3 phases at the T junctions and 4 at n2/n3. The default 2-phase plan with
  permissive crossing turns locked up inside n2. GreedyHAP gridlocked at seed 0: 880
  vehicles in the network and 113 waiting to enter, while differing from MaxPressure in
  only 32 of 2,880 decisions. Vehicles were stuck on n2's internal lanes while its
  arterial phase was green. Approach-wise phasing is common at Indian signals. With it,
  FixedTime, MaxPressure and GreedyHAP ran 3 seeds each without gridlock.
- **Demand:**
  - OD set: every entry to every exit except its own stub (56 pairs). Lane-gravity weights
    (entry lanes × exit lanes), normalised so the total equals one S1/S2-style OD per
    entry.
  - AM-peak direction factor: 2s westbound (to the city), 2(1 − s) eastbound, with
    s = `inbound_share` = 0.6. **This is an assumption**; no count data exist.
  - Same two-peak profile and composition dispersion as S1/S2. The UVH-26 composition
    replaces the fleet shares once the dataset is available.
- Shared code paths are unchanged: S1/S2 routes and movement demand rebuild byte-identically.

## Limits

- No turn pockets: OSM has no `turn:lanes` here, and satellite imagery was not available to
  this session. The author may wish to check lane counts and pockets against imagery.
- OSM tags OMR at 2 lanes per carriageway. If imagery shows 3, change it in the extract
  step, not by hand.
- 4 signals rather than 5. The RESCO arterial benchmark (`arterial4x4`) also uses 4.

## Next

Capacity and demand scale via `scripts/calibrate_demand.py --scenario s3`, read-only. The
values go into `demand.*.s3_omr` through an addendum to this record, after which S3 can
enter E1/E2/E3.
