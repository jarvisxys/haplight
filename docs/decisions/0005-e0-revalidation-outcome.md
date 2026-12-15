# 0005 — E0 re-validation outcome (ACCEPTED by the author 2026-12-15; step 1 applied)

Status: the author approved applying this record, then E0b and E5. Step 1 is applied in
`configs/default.yaml` (per_metre_width 0.2533, a_bar_calibrated.hcm 8.153,
storage_reference visible) and spillback metrics take `storage_reference(env)`. Steps 2–3
follow in decision 0006.

Date: 2026-12-15. Pre-registration `experiments/E00_revalidation/prereg.md` (tag `prereg-E00`),
analysis `experiments/E00_revalidation/analysis.py` (committed before results). Code revision
`4c3e236` on the college server (libsumo, SUMO 1.27.1). All outputs, logs and the report
`e0_report.json` are in `D:\haplight-data\runs\server\e0\`.

## Rule outcomes

| Rule | Item | Current | E0 (5 seeds, mean ± 95 % half-width) | Verdict |
|---|---|---|---|---|
| R1 | `demand.capacity_veh_per_h.s1_arterial` | 4481.8 | 4508.1 ± 81.5 (+0.6 %) | re-verified |
| R1 | `demand.capacity_veh_per_h.s2_grid` | 6543.3 | 7212.1 ± 719.8 (+10.2 %) | re-verified (change inside the CI; see note 3) |
| R1 | `hap.saturation_flow.per_metre_width` | 0.55 | 0.2533 ± 0.0023 (−54 %) | **replace** |
| R1 | `fleet.a_bar_calibrated.hcm` | 7.686 | 8.153 ± 0.060 (+6.1 %) | **replace** |
| R2 | `nets/arterial5/a_bar_per_movement.json` | installed | median change 1.8 %, 18 % of movements meet R1 | **replace** (see sequencing) |
| R2 | `nets/grid4x4/a_bar_per_movement.json` | installed | median change 2.9 %, 28 % meet R1 | **replace** (see sequencing) |
| R3 | A5 (composition invariance) | — | supported in 5/5 seeds; ν = 0.027–0.071 | supported, Theorem 1 unconditional |
| R4 | filter B (ablation) | seed 0 | S1 CV 14.3 % (seed 0 = 43.4, mean 36.3); S2 CV 4.6 % | S1: the filter ablation uses the 5-seed mean |
| R5 | storage reference | edge | max true visible occupancy at v/c 1.05: 1.07 (S1), 1.10 (S2), in [0.85, 1.15], κ = 1 | **`hap.storage_reference: visible`**, θ = 0.15 |
| R6 | spillback metrics | edge storage | true queue ≥ 0.9 × edge storage in 0 of all samples | **re-base to visible storage** |

Other C1 results: measured ε = 0.16–0.17 per seed (worst case ε* = 0.45). The Lemma 1 support
held in every seed. HCM weights stay preferable to area weights: ε + ν is 0.085 vs 0.108.

## R5 detail: activation rate of the storage barrier at θ = 0.15

Fraction of (intersection, decision) pairs with any movement's barrier below 1. This is
open-loop: the states come from the driver. 5 seeds each.

| Scenario | v/c | FixedTime | GreedyHAP | MaxPressure |
|---|---|---|---|---|
| S1 | 0.85 | 0.01 % | 0 | 0 |
| S1 | 0.95 | 0.17 % | 0.04 % | 3.5 % |
| S1 | 1.05 | 1.1 % | 1.4 % | 4.5 % |
| S2 | 0.85 | 0.02 % | 0 | 0 |
| S2 | 0.95 | 0 | 0 | 1.1 % |
| S2 | 1.05 | 2.2 % | 1.6 % | 0.6 % |

On the current edge scale the barrier never activates at θ = 0.15, in any cell. On the visible
scale it is silent at nominal demand, so it has no nominal cost by construction, and it engages
in 1–5 % of decisions under stress. That is the profile of a safeguard. The sensitivity values
(θ = 0.10 / 0.25) are in the report. Whether it lowers deadlock is H6, tested in E4.

Per-episode context from the same runs (median ATT in s, gridlocks out of 5):

| Scenario | v/c | FixedTime | GreedyHAP | MaxPressure |
|---|---|---|---|---|
| S1 | 0.85 | 235.4 / 0 | 236.2 / 0 | 239.0 / 0 |
| S1 | 0.95 | 292.4 / 0 | 301.1 / 0 | 287.4 / 1 |
| S1 | 1.05 | 354.6 / 1 | 375.4 / 2 | 357.8 / 3 |
| S2 | 0.85 | 229.4 / 0 | 213.6 / 0 | 216.7 / 0 |
| S2 | 0.95 | 249.9 / 0 | 225.5 / 0 | 249.7 / 2 |
| S2 | 1.05 | 272.2 / 1 | 242.8 / 0 | 244.9 / 1 |

FixedTime is the strongest classical controller on S1 at every load. GreedyHAP is clearly the
strongest on S2. This matches decision 0003 and supports reporting both as co-primary
(decision 0004).

## Notes

1. **μ is the large change.** v2 never calibrated `per_metre_width`. At 0.55, a 3-lane approach
   (10.5 m) gives 5.8, clipped to `max_mu` 3.0, while a single lane gives 1.93: a 1.56× ratio for
   3× the width. At 0.2533, μ is 0.89 for one lane and 2.66 for three, both inside
   [min_mu, max_mu] and proportional to width. C2 measured this on the same lane geometry as
   S1/S2 (3 × 3.5 m, 13.89 m/s). The change alters every controller: GreedyHAP and MaxPressure
   weight phases by `env.mu`, and FixedTime's Webster splits use it too. It also changes the RL
   observation and the CAS pressure scale; the `total_queue` reward does not use μ.
2. **C1 fixes found during E0.** C1 now measures x̂/x against ā*, and checks the Lemma 1 bounds
   at ā* (commits `4c3e236`, `e9914ac`). The bounds change did not alter any outcome: the
   ratios 0.83–0.92 lie inside both sets of bounds.
3. **S2 capacity.** The per-seed plateau throughputs range from 6369 to 7867, so the +10 % is not
   distinguishable from the current value at n = 5. It stays; the noise itself is worth knowing
   for E4's v/c levels.

## Sequencing (proposed)

μ feeds GreedyHAP, which drove the capacity sweep, the ā_m counts, B and the occupancy
episodes. Those four measurements describe the *old* μ. C1 and C2 do not depend on μ or ā, so
they stand. Proposed order:

1. Apply `per_metre_width: 0.2533`, `a_bar_calibrated.hcm: 8.153`, `storage_reference: visible`,
   and re-base `metrics.spillback_stats` to `env.storage_visible`.
2. **E0b**: re-run E0-K, E0-A, E0-B and E0-S on the new constants, under the same rules
   R1/R2/R4/R5, with an amendment to the E0 pre-registration committed first. Also record the
   new median positive P* (as in D01), so the E5 C grid's relative position is known. The grid
   values stay as the author fixed them.
3. Apply E0b's ā_m files, and capacity if R1 replaces it (nets rebuilt if `scale_nominal`
   changes). Then E5 (tag `prereg-E05C`).

Runs before step 1 (P01, D01, the theorem-check grid is unaffected: no SUMO) are not compared
with runs after it.

## Applied changes (2026-12-15)

- `configs/default.yaml`: per_metre_width 0.2533, a_bar_calibrated.hcm 8.153,
  storage_reference visible.
- `scripts/h1_evidence.py` passes `storage_reference(env)` to `metrics.spillback_stats`.
- `tests/test_env.py::test_mp_beats_fixed_time` asserted a research outcome (MP beats FT on S1,
  seed 0). With the calibrated μ it fails: 182.4 s vs 178.5 s, the same ordering E0 and P01
  found. It is now `test_mp_and_fixed_time_sanity`, which checks only that the two are within
  10 % of each other.
