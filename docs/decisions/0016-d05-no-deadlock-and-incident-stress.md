# 0016 — D05 pilot: no deadlock on the protected nets; lane-closure incident added for D06

Date: 2026-12-16. Status: recorded (pilot rules applied; one opt-in stress added; no existing
value changed). Context: `experiments/E04_deadlock_power/pilot.md` (D05), decisions 0012-0014.
Data: `D:\haplight-data\runs\D05_deadlock_pilot\` (`episodes.csv`, `manifest.json`), 540
episodes, revision and config hash in the manifest.

## D05 outcome

**No method deadlocked in any of the 540 episodes** (decision 0014 definition: vehicles
inside and no trip completed in the last `evaluation.deadlock_window_s` = 300 s). This covers
S1, S2 and S3, FixedTime, MaxPressure, GreedyHAP, GreedyHAP-SA and CABP, at v/c 0.95, 1.05,
1.20 and 1.35 and both surges. It is not a measurement artefact:

- teleporting is off (`--time-to-teleport -1` in the env and the nets' sumocfg);
- the largest gap between consecutive trip completions in any episode is 118 s;
- every episode completed at least 71 trips in its last 300 s.

What the stress does produce is **unserved demand** (an insertion backlog at the entry
edges): every method in every episode at v/c 1.35 on S1 and S3 and with the surge at v/c
1.05; FixedTime in most S1 cells; adaptive methods at almost every S3 level. The network
congests and backs up to its entries, but it never locks.

### Pilot rules (fixed before the data)

1. E4 keeps the plan's cells (v/c 0.95, 1.05, surge). Unchanged.
2. No ladder level has a deadlock for MaxPressure, GreedyHAP or FixedTime in any scenario,
   so **no "high stress" cell is added** by this rule. A cell with no deadlock reports "no
   deadlock observed in n episodes" with the Wilson upper bound: 0/300 gives 1.26 %.
3. Power: with no deadlock events, no discordant pairs exist and the within-pair correlation
   is undefined (`power.py --pilot`: phi = nan). The independent-events calculation gives
   n = 300 for 5 % vs 1 %, but if the true rates are zero no n has power: **on these cells H6
   and the stress half of H4 cannot be tested as deadlock-rate comparisons.**
4. Theta: the storage barrier (θ = `hap.storage_aware_theta` = 0.15) engages in at most 1.2 %
   of GreedyHAP decisions and 3.4 % of MaxPressure decisions (FixedTime 14.9 %, at v/c 1.35).
   Storage-aware greedy picks a different phase from plain greedy in at most 0.17 % of
   decisions; 82 of 108 paired episodes are identical, and the largest ATT difference is
   2.1 %. **θ is not changed:** the data give no basis for any other value, and at θ = 0.30
   the barrier still engages in only about 10 % of decisions.
5. This record is written before E4's prereg.

## Added: a lane-closure incident (the plan's stress variant, not built until now)

The plan's stress list includes "a lane-closure incident", and a blocked lane is the usual
trigger of gridlock in practice: spillback from a capacity drop that propagates upstream.
Before E4's cells are frozen, diagnostic **D06** (`pilot_incident.md`) runs it. The incident
is fixed here, before any incident episode has run:

- **What:** a broken-down car (`car_od_incident`, a copy of the car type) stopped in the kerb
  lane (SUMO lane 0) for `stress.incident.duration_s` = 900 s from `start_s` = 1800 s.
  This is the same window as `demand.surge`. It is placed `dist_from_stopline_m` = 100 m
  upstream of the downstream stop line, inside the 200 m catchment, so detection sees it as
  a camera would.
- **Effect:** traffic can pass it in the other lanes (2 on S1/S2, 1 on S3) and merge back,
  so it cuts capacity without closing the link. Closing the link outright would force a
  gridlock by construction.
- **Where:** the signal-to-signal link with the most scheduled vehicles. Routes come from
  SUMO's own router on the empty network, which is the route each vehicle gets at insertion.
  Ties go to the link whose downstream junction receives the most scheduled vehicles, then
  to the smallest id (`src/stress.py`).
  - Length-shortest paths were rejected because on the grid they differ from SUMO's routes
    for 10 of 16 OD pairs and would put the demand on the boundary links.
  - Resolved on the production nets as follows. The pilot logs the link per episode
    (`incident_edge`), and that column is authoritative.
    - S1 `n0_1_n0_2`: 1,058 vehicles. It is tied with three other links into and out of
      the middle junction; the junction-load key, then the id, settles the tie.
    - S2 `n1_0_n2_0`: 1,219 vehicles, tied with `n2_3_n1_3`.
    - S3 `n3_n2`: 870 vehicles, tied with `n2_n1`.
- **Bookkeeping:** the car is not a trip and is left out of the pending and in-network counts.
  It does occupy its lane, so the queue and storage measurements see it.
- **Scope:** opt-in (`HAPLightEnv(incident=...)`, `stress:` block in `configs/default.yaml`).
  No existing run reads it. Tested in `tests/test_stress.py`.

## Side finding for E1 (recorded, no change): adaptive control loses to FixedTime on S3

On S3 at v/c 0.95, FixedTime has ATT 372 s and no backlog, against MaxPressure 470 s,
GreedyHAP 484 s and CABP 453 s, each with a backlog. At v/c 1.05 it is FixedTime 404 s
against 483–526 s. A one-seed diagnostic (seed 7000, S3 v/c 0.95) shows why:

| | share of time on green | switches/h (n0–n3) | mean green (s) |
|---|---|---|---|
| FixedTime | 0.81 | 120–153 | 23–30 |
| MaxPressure | 0.71 | 188–235 | 15–19 |
| GreedyHAP | 0.71 | 189–235 | 15–19 |

Every switch costs a full 5 s step of clearance (`signal.yellow_s` + `all_red_s`). With
10 s minimum green and 5 s decisions, the greedy pressure controllers switch so often that
they lose about 10 points of green time on S3's four-phase junctions with long links. On S1
and S2 they do not lose to FixedTime.

This is a property of the slot-based baselines under protected phasing, not a bug. It is
recorded because FixedTime is a co-primary baseline (author, 2026-12-15) and E1 will likely
show it on S3. A learned policy can learn to hold phases, so the comparison stays as
pre-registered. Changing the baselines' minimum green or decision interval would be a design
change for the author and is not made here.

## Consequence for the paper (for the author)

The safety pillar ("robustness, safety (gridlock), certified guarantee") rests on deadlocks
happening without a storage-aware or certified controller. On the protected nets under
demand stress they do not happen, for any method. If D06's incident also produces none, E4
can only report upper bounds, and the safety claim narrows to the certificate (theory) plus
"no deadlock observed". That framing choice is the author's; this record only fixes the
facts and the incident stress.
