# 0013 — E0c: calibration of the protected-phasing S1/S2 nets

Date: 2026-12-15. Status: stage 1 (capacity, demand scale) applied; stage 2 (ā_m, B, κ,
D01) pending. Pre-registration: `experiments/E00_revalidation/prereg_E0c.md`, tag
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

## Stage 2

Pending: ā_m files (S1, S2, S3), filter threshold B, κ and the occupancy check, D01.
Filled in when `jobs_e0c_stage2.tsv` finishes.
