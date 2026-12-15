# 0004 — Author review of decisions 0001–0003: C grid, E0 scope, fixed-time as co-primary

Date: 2026-12-15. Decided by the author (Aditya Kumar) after reviewing decisions 0001–0003
and `experiments/E00_revalidation/prereg_DRAFT.md`.

## 1. CAS operating point

- `rl.cas.C = 6` stays as the **provisional** default (decision 0003). It is not the E1 value
  until E5 says so.
- E5 pre-registers a C grid {0, 3, 6, 12, 25, 50} (γ = 0, decision 0001), evaluated at both
  η = 0 and η = 0.6, with FixedTime in the decision criterion. The E1 operating point is chosen
  from that grid by the pre-registered rule, on validation seeds only.
- Pre-registration: `experiments/E05_cas_grid/prereg.md`.

## 2. E0 re-validation: approved, with conditions

- Fix the fresh-process issue in the calibration scripts first (one episode per process,
  `maxtasksperchild=1`, listed in `tests/test_episode_isolation.py`).
- E0 runs **read-only**: no script writes `configs/default.yaml` or `nets/*/a_bar_per_movement.json`.
  A value changes only through a decision record that cites the E0 output.
- Storage threshold θ: **re-define θ relative to the corrected occupancy scale**, report its
  activation rate, and evaluate it under E4 stress conditions (v/c 0.95, 1.05, surge).
  Keeping θ = 0.15 on the current scale is not acceptable, because it never activates
  (decision 0001).

## 3. Fixed-time control is a co-primary baseline

- FixedTime appears in **every** results table and in **every** pre-registration's decision
  criteria alongside greedy HAP, not only as context.
- The paper's claims are framed around **robustness** (sensing noise, stress), **safety**
  (gridlock / deadlock) and the **certified guarantee** (CAS stability bound), not only mean
  travel time on S1. Decision 0003 showed that on S1 at nominal demand CAS C = 6 is level with
  FixedTime on mean ATT; that result stands and is reported, not hidden.
- Consequence for hypotheses: H2's "beats greedy HAP by ≥ MPE" is reported next to the same
  comparison against FixedTime. Any change to the wording of H2–H4 in the plan or the paper is
  made after the experiments, through a decision record (CLAUDE.md: no `paper/*.tex` edits
  while experiments run).

## Order of work

1. Isolation fix in `scripts/calibrate.py`, `scripts/calibrate_demand.py`,
   `scripts/calibrate_estimator.py`; read-only by default.
2. E0 pre-registration (`experiments/E00_revalidation/prereg.md`, tag `prereg-E00`), run on the
   college server, then decision records for any value that changes.
3. E5 C grid (tag `prereg-E05C`) on the post-E0 configuration, then the E1 operating point.
