# E0 — Re-validation after the 8× fix (DRAFT, needs author review before launch)

Status: draft written 2026-12-15 during an unattended session. Not tagged, not launched.
Plan: experiment E0, "C1/C2 (5 seeds), capacity scales, ā_m refit, B, storage threshold →
corrected config + decision record".

## Why this is not launched yet

1. **Episode isolation.** `scripts/calibrate.py`, `scripts/calibrate_demand.py`,
   `scripts/calibrate_estimator.py` and `scripts/h1_evidence.py` run several episodes one after
   another in one process. CLAUDE.md requires one fresh process per episode
   (`maxtasksperchild=1`). Each needs its episode loop moved into a
   `Pool(maxtasksperchild=1)` and an entry in `tests/test_episode_isolation.py`'s
   `SCRIPTS_WITH_PER_EPISODE_POOLS` before it produces valid v3 evidence.
2. **Write-back.** `calibrate_demand.py` writes `demand.*` into `configs/default.yaml` and
   `calibrate_estimator.py` installs `nets/*/a_bar_per_movement.json` unless run with
   `--no-write` / `--no-install`. E0 must run read-only and change values only through the
   decision rule below and a decision record.
3. **Seeding.** `calibrate.py` (C1/C2) runs a single seed; the plan asks for 5.
4. **Storage threshold θ.** Decision 0001 found θ = 0.15 never engages on S1/S2 (occupancy
   ≤ 0.50 < 0.85). Re-validating θ is a design question for the author (keep storage-aware
   pressure as an inactive safeguard, or re-define the barrier relative to the corrected
   occupancy scale), not only a re-measurement.

## Proposed measurements (all on the college server, libsumo, seeds 0–4 unless stated)

| Item | Script (after the isolation fix) | Output compared with the current value |
|---|---|---|
| C1 estimator error | `calibrate.py --only c1`, 5 seeds | Lemma 1 support and the realised error distribution |
| C2 composition invariance (A5) | `calibrate.py --only c2`, 5 seeds | flatness of weighted discharge; `hap.saturation_flow.per_metre_width` |
| Capacity scales | `calibrate_demand.py --no-write --extra-seeds 4` | `demand.capacity_veh_per_h`, `scale_nominal`, `scale_surge` per scenario |
| ā_m per movement | `calibrate_estimator.py --no-install`, seeds 0–4 | `nets/{arterial5,grid4x4}/a_bar_per_movement.json` |
| Filter B (ablation only) | `safety_filter.calibrate_threshold`, seeds 0–4 | B at P90 (the filter is now an ablation, CAS is primary) |
| Storage occupancy scale | `scripts/cas_set_size.py`-style recording of downstream occupancy, greedy and random drivers | distribution vs θ (see point 4) |

## Proposed decision rule (to confirm)

- A calibrated value is replaced only if the 5-seed mean differs from the current value by more
  than its 95 % CI half-width AND by more than 2 % relative; otherwise the current value stands
  and E0 records "re-verified".
- C2: A5 is "supported" if the weighted discharge varies by less than the C-3 tolerance across
  the 2W-share sweep in every seed; otherwise Theorem 1 is stated as conditional (plan C1).
- Every replacement is one decision record in `docs/decisions/`, and runs produced before the
  replacement are not compared with runs after it.
