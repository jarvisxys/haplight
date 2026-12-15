# E0 — Re-validation after the 8× fix (pre-registration)

Approved by the author on 2026-12-15 (decision 0004). Written and committed before launch;
tag `prereg-E00`. Plan: experiment E0, "C1/C2 (5 seeds), capacity scales, ā_m refit, B, storage
threshold → corrected config + decision record".

## Conditions met before launch

1. **Episode isolation.** `scripts/calibrate.py`, `calibrate_demand.py` and
   `calibrate_estimator.py` now run every SUMO episode in its own spawned process
   (`Pool(maxtasksperchild=1)`), and so do the two new E0 scripts (`storage_occupancy.py`,
   `filter_threshold.py`). All five are listed in `tests/test_episode_isolation.py`.
2. **Read-only.** No E0 script writes `configs/default.yaml` or `nets/*/a_bar_per_movement.json`:
   write-back needs `--write-config` / `--install`, which E0 does not pass
   (`tests/test_calibration_scripts.py`).
3. **C1 reference fixed.** C1 measured x̂/x with the config's calibrated ā (7.686) but derived
   the suggested ā from the minimax ā* (9.485); the Lemma 1 support is also stated for ā*. C1 now
   measures against ā* explicitly (test `test_c1_ratio_is_against_minimax_a_bar`).
4. **Seeds.** `calibrate.py --seeds` replaces the single hard-coded seed.

## Runs (college server, libsumo, SUMO 1.27.1, one code revision, recorded in each output)

| ID | Command | Seeds |
|---|---|---|
| E0-C | `calibrate.py --seeds 0 1 2 3 4 --out results/e0/c1c2` | 0–4 |
| E0-K | `calibrate_demand.py --scenario s1 --extra-seeds 4 --out results/e0/capacity_s1.json` (and `s2`) | 0–4 near the knee |
| E0-A | `calibrate_estimator.py --seeds 0 1 2 3 4 --out results/e0/abar` | 0–4 (sweep seed 0) |
| E0-B | `filter_threshold.py --seeds 0 1 2 3 4 --out results/e0/filter_B.json` | 0–4 |
| E0-S | `storage_occupancy.py --seeds 6000 6001 6002 6003 6004 --vcs 0.85 0.95 1.05 --out results/e0/occupancy` | 6000–6004 |

The capacity grid is the script default (0.5 … 8, 1800 s episodes). If the sweep reports no
plateau (`knee_found = false`), that scenario is re-run once with `--scale-grid 0.5 1 1.5 2 3 4 6
8 10 12 16`, and only the re-run is used.

Known limitation: calibration seeds 0–4 share IDs with the test seeds. The calibrations fit
environment constants, not policies, and use different demand files (sweep scales).

## Outcomes and decision rules (fixed now; `experiments/E00_revalidation/analysis.py`)

**R1 — scalar constants.** For each value below, compute a per-seed estimate, the 5-seed mean
and a 95 % t-interval. Replace the current value only if the mean differs from it by more than
the CI half-width AND by more than 2 % relative; otherwise record "re-verified".

| Constant | Current | Per-seed estimate |
|---|---|---|
| `demand.capacity_veh_per_h.<scenario>` | 4481.8 / 6543.3 | mean throughput over the plateau scales (plateau from the seed means, as in the script) |
| `demand.scale_nominal`, `scale_surge` | derived | recomputed from the capacity for v/c 0.85 / 1.05 if the capacity is replaced |
| `hap.saturation_flow.per_metre_width` | 0.55 | C2 discharge in the configured weight units (`hcm_pcu_per_s`), averaged over the 2W sweep, divided by the approach width (3 × 3.5 m) |
| `fleet.a_bar_calibrated.hcm` | 7.686 | ā* × median(x̂/x) of C1 under HCM weights |

**R2 — ā_m per movement.** Over movements present in all 5 seeds: replace
`nets/<scenario>/a_bar_per_movement.json` with the 5-seed mean if the median absolute relative
change exceeds 2 %, or if more than 10 % of movements meet the R1 criterion individually.

**R3 — A5 (C2).** A5 is supported in a seed if the HCM-weighted discharge CV is below half the
vehicle-count CV (the script's existing rule). Supported overall if it holds in ≥ 4 of 5 seeds;
otherwise Theorem 1 is stated as conditional on A5 (plan C1). ν (the A5 violation) is reported
with its seed range.

**R4 — filter B (ablation only).** B is computed at run time from seed 0, so it has no config
value. If the seed CV of B exceeds 10 %, the filter ablation uses the 5-seed mean instead of
seed 0 (recorded); otherwise no change.

**R5 — storage threshold θ (author decision 0004: re-define θ relative to corrected
occupancy).**
- Corrected occupancy of a movement: o_c = x̂ / S_vis, with
  S_vis = storage × min(1, L_catch / L_edge). This is the storage the sensor can see: x̂ and the
  true queue count only vehicles within `hap.catchment_length_m` = 200 m of the stop line,
  while `env.storage` covers the whole 300–400 m edge. It has no fitted parameter.
- Validity check: the maximum true visible occupancy (true queue / S_vis) at v/c 1.05, pooled
  over drivers and seeds, should lie in [0.85, 1.15], meaning a jammed catchment reads about 1.
  If it does not, a packing factor κ = P99.9 of the true visible occupancy at v/c 1.05 is used,
  o_c = x̂ / (κ S_vis).
- θ keeps its meaning and value: the barrier engages when 1 − o_c < θ = 0.15 (not tuned).
  Sensitivity θ ∈ {0.10, 0.25} is reported, not chosen.
- Reported: activation rate = fraction of (intersection, decision) where at least one movement's
  barrier is below 1, per scenario × v/c × driver (GreedyHAP, MaxPressure, FixedTime), on the
  current scale and on the corrected scale. This is open-loop: states come from the driver.
  The closed-loop effect of storage-aware HAP on deadlock is H6, tested in E4 under stress
  (v/c 0.95, 1.05, surge; n = 200 paired episodes per cell, its own pre-registration).
- Implementation after the decision record: a config switch `hap.storage_reference: edge |
  visible` (default `edge` until then), used by `hap_pressure_inputs` (greedy HAP-SA and CAS).

**R6 — spillback metrics.** Report the fraction of samples with true queue ≥ 0.9 × edge storage
(`hap.spillback_threshold`). If it is zero at every v/c, the spillback metrics
(`metrics.spillback_stats`) cannot fire on the current scale; the decision record then re-bases
them to S_vis, and the v2 spillback findings (changelog P1c-4) are re-examined before the
paper uses them.

## How changes are applied

All replacements found by R1–R6 go into one decision record (0005) with old → new values and
the E0 output paths. They are applied after the author reviews that record, because a change
to μ, capacity or ā alters every controller. Runs before the change (including P01) are not
compared with runs after it. FixedTime is reported next to greedy HAP in every E0 table that
compares controllers (decision 0004).
