# 0013 — E0c: calibration of the protected-phasing S1/S2 nets

Date: 2026-12-15. Status: applied (stage 1 and stage 2). Two open items for the author at the end. Pre-registration: `experiments/E00_revalidation/prereg_E0c.md`, tag
`prereg-E00c`. Cause: decision 0012 (author's option C, protected approach-wise phasing).
Applied without a further author review, as the prereg states.

## Stage 1: capacity and demand scale (rule R1)

Server, revision 98bc066, `calibrate_demand.py --extra-seeds 4 --workers 12`, 1800 s
episodes under GreedyHAP. Outputs: `D:\haplight-data\runs\server\e0c\capacity_s{1,2}.json`.

Mean throughput (veh/h) per demand scale; scales from the knee on have 5 seeds, the
others 1:

| scale | 0.5 | 1.0 | 1.5 | 2.0 | 3.0 | 4.0 | 6.0 | 8.0 |
|---|---|---|---|---|---|---|---|---|
| S1 | 1552 | 2590 | 2706 | 2818 (1) | 3012.8 | 3070.0 | 3048.8 | 2992.0 |
| S2 | 2064 | 3804 | 4968 | 5381.6 | 5654.8 | 5656.4 | 5934.4 | 6056.4 |

The script's plateau is scales 2.0–8.0 on both nets. Values applied to
`configs/default.yaml`:

| key | 2-phase value (superseded) | protected value |
|---|---|---|
| `demand.capacity_veh_per_h.s1_arterial` | 4044.2667 | 2988.32 |
| `demand.capacity_veh_per_h.s2_grid` | 6543.3333 | 5736.72 |
| `demand.scale_nominal.s1_arterial` (v/c 0.85) | 1.0610 | 0.7840 |
| `demand.scale_nominal.s2_grid` | 1.2875 | 1.1288 |
| `demand.scale_surge.s1_arterial` (v/c 1.05) | 1.3106 | 0.9684 |
| `demand.scale_surge.s2_grid` | 1.5904 | 1.3943 |

Nominal check (3600 s at the new scale_nominal, GreedyHAP): S1 2,452 trips, ATT 291.7 s,
AQL 89.1, no insertion backlog; S2 4,672 trips, ATT 316.3 s, AQL 212.0, no insertion
backlog.

S1 and S2 nets were rebuilt (`build_nets.py --scenario s1`, `--scenario s2`); only the
route files and `movement_demand.json` changed (net files differ by the generation
timestamp only, which was kept at the committed version).

### Notes

1. **Capacity fell, as expected.** Protected phasing gives each left turn its own green
   instead of filtering it through opposing gaps, so the same cycle carries less: −26 % on
   S1 (5 signals in a row, where every corridor movement meets every signal), −12 % on S2.
   The 2-phase values are not comparable (prereg), so they are replaced, not tested.
2. **Plateau sensitivity.** The plateau includes scale 2.0, which sits below the later
   scales on both nets (S1 has only one run there). Without it the capacity would be 3030.9
   (S1, +1.4 %) and 5825.5 (S2, +1.5 %). That is inside the run-to-run spread (per-run SD over
   the plateau: 92.5 on S1, 328.2 on S2), so the pre-registered rule's value stands.
3. **S2 runs heavier than S1 at the same v/c.** At nominal demand S2 has AQL 212 (16
   signals) against S1's 89 (5 signals); per signal they are similar (13.2 and 17.8).

## Stage 2 (server, revision e0e241c; outputs `D:\haplight-data\runs\server\e0c\`)

### E0-A: ā_m per movement (rule R2)

5 seeds (0–4) at each net's new scale_nominal, dispersion 0.5, GreedyHAP with the count
channel. Change against the installed files, over movements present in all 5 seeds:

| net | movements | median abs. change | movements > 10 % | rule | applied |
|---|---|---|---|---|---|
| S1 `arterial5` | 50 | 2.30 % | 1 | median > 2 % | replace |
| S2 `grid4x4` | 192 (189 in all seeds and installed) | 2.24 % | 6 | median > 2 % | replace |
| S3 `omr4` | 36 | none installed | – | install as measured (prereg) | install |

`nets/<net>/a_bar_per_movement.json` is each net's 5-seed mean, as in decision 0006. The 3
S2 movements seen in fewer than 5 seeds enter with their mean over the seeds that saw them.
The largest S2 changes are on lightly used boundary turns (e.g. `stub10_n3_0->n3_0_stub11`
6.48 → 11.04), where a handful of vehicles set the mix. ā_m now ranges 7.72–10.31 (S1),
7.44–11.44 (S2) and 8.95–9.91 (S3).

The three-way diagnostic (S1, one seed, 1800 s) shows no estimator ordering beyond seed
noise: at d = 1, AQL is 157.1 (global ā), 156.3 (count), 162.7 (per-movement). It is reported,
not used.

### E0-B: filter threshold B (rule R4)

S1 per seed 28.94, 26.50, 31.65, 27.52, 28.23 (CV 6.8 %); S2 20.86, 22.59, 23.56, 21.53,
23.54 (CV 5.4 %). Both CVs are below 10 %, so the filter ablation keeps B from seed 0 at run
time. No change.

### D01: CAS pressure scale

Median positive P* under greedy HAP (10 seeds, 3600 s): S1 19.08 (η 0) / 18.45 (η 0.6); S2
15.61 / 15.61 (all-G nets, decision 0006: S1 19.0 / 20.9, S2 11.3 / 11.4). The provisional
C = 6 is 0.31 × P* on S1 and 0.38 × P* on S2, and the E5 grid {0, 3, 6, 12, 25, 50} spans
0–2.6 × P* on S1 and 0–3.2 × P* on S2. The grid stays as pre-registered. With C = 0.5 × P* the
mean certified set has 1.9 phases on both nets (decisions where a switch is allowed).

### E0-S: κ and the occupancy check (rules R5, R6)

90 episodes (S1, S2 × v/c 0.85, 0.95, 1.05 × FixedTime, MaxPressure, GreedyHAP × seeds
6000–6004); `experiments/E00_revalidation/analysis.py` on the E0c outputs
(`e0_report.json`).

- **R5.** The maximum true visible occupancy at v/c 1.05 is 1.078 (S2) and 1.004 (S1),
  inside [0.85, 1.15]. So no packing factor is used: `hap.storage_packing` 0.947 → **1.0**
  (0.947 was measured on the all-'G' nets, decision 0006).
- **Activation.** On the corrected scale at θ = 0.15, the storage barrier engages in 0 % of
  decisions under MaxPressure and GreedyHAP in every cell, and in at most 1.2 % under
  FixedTime (S2, v/c 1.05). The edge scale never engages. At these demands storage-awareness
  is inert on S1 and S2; GreedyHAP-SA equals GreedyHAP, and the CAS's storage term matters
  only under E4's stress conditions (H6).
- **R6.** True queue ≥ 0.9 × edge storage never happens; the spillback metrics stay on the
  visible scale (decision 0005).

Median ATT / AQL and gridlock flags out of 5:

| net | v/c | FixedTime | MaxPressure | GreedyHAP |
|---|---|---|---|---|
| S1 | 0.85 | 335.1 / 134.7, 1 | 294.9 / 98.4, 0 | 305.2 / 102.3, 0 |
| S1 | 0.95 | 360.8 / 162.1, 5 | 346.0 / 153.1, 0 | 351.0 / 148.6, 0 |
| S1 | 1.05 | 364.9 / 182.3, 5 | 412.1 / 237.2, 0 | 423.3 / 232.8, 0 |
| S2 | 0.85 | 409.1 / 385.3, 0 | 303.5 / 210.3, 0 | 320.2 / 217.3, 0 |
| S2 | 0.95 | 452.0 / 511.5, 0 | 331.3 / 278.0, 0 | 346.9 / 288.6, 0 |
| S2 | 1.05 | 479.8 / 622.0, 3 | 364.9 / 370.7, 0 | 388.5 / 396.3, 0 |

GreedyHAP's ATT is 3–6 % above MaxPressure's in every cell (area estimator, η = 0). H1 is
E2's question (count estimator, dispersion sweep); this is reported, not tested.

### Open items for the author (found here, not decided)

1. **"Gridlock" for FixedTime on S1 is an insertion backlog, not a deadlock.** Re-running
   FixedTime on S1 (seed 6003 at v/c 0.85, seed 6000 at v/c 0.95) shows the network flowing
   to the end (vehicles in the network falling from 385–487 at 50 min to 209–251 at 60 min)
   while 10–19 vehicles wait to enter at one boundary approach (`stub1_n0_0`, the side
   street at n0_0). The flag `gridlock = pending insertions at the end` marks this as
   gridlock. MaxPressure on the same seeds has no backlog. The paper should call it
   "unserved demand at the end" or separate it from network deadlock (vehicles in the network
   not decreasing). Recommendation: report both, with deadlock defined on the in-network
   count, before the E1 prereg is written.
2. **FixedTime's plan is designed on the hourly mean demand.** `movement_demand.json` holds
   each movement's mean over the two-peak profile (211.68 veh/h for every S1 OD flow; the
   10-minute periods run 117.6–305.8, peak 1.44 × mean). Webster on the mean under-serves the
   peaks, and n0_0's 184 s cycle leaves the side street behind. Practice designs fixed-time
   plans on peak-period flows. Recommendation for E1: FixedTime designed on the peak
   10-minute flows of each movement, with the mean-flow plan reported as a secondary column.
   This changes a co-primary baseline (decision 0004), so it is the author's decision. E5's
   rule is not affected: GreedyHAP, with no gridlock in any cell, sets the eligibility bound.

## Order of the re-runs

E2 (H1 dose-response) was launched once stage 1 was applied (tag `prereg-E02-r2`, revision
51d7beb): its rule uses AQL under the count estimator, which needs no stage-2 value.
Correction to the E2 amendment's wording: the spillback measure is not purely geometric. It
uses `env.storage_visible`, which includes κ, so E2r's spillback figures use the pre-0013
κ = 0.947. Spillback is reported in E2, not part of its rule, and the barrier analysis above
finds the visible storage almost never approached at these demands; the E2 report states the
κ it used. G01 runs before E5 rather
than after it, so that its rule 3 (a reward change forces an E5 re-run) is known before E5's
compute is spent. The rules themselves are unchanged.
