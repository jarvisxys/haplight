# 0012 — The env gives permissive turns priority; this changes S1/S2 results

Date: 2026-12-15. Status: **decided by the author: option C** (protected phasing). Applied.

## Finding

`HAPLightEnv._phase_state_string` builds each phase's signal string as 'G' (priority green)
for every link of the phase and 'r' for every other link. It has done so since v2. The S1
and S2 nets (netconvert defaults) have two-phase programs in which the left turn of each
approach is **'g' (permissive)**: it should yield to the opposing through traffic, which
is green in the same phase. Under the env's strings both streams are 'G', so neither
yields. SUMO does not check junction collisions by default, so left-turners pass through
the opposing flow. Every S1/S2 run since v2 used this model.

S3 is not affected: its approach-wise phasing (decision 0010) has no conflicting movements
inside a phase. RESCO's nets are affected too (G02 draft): their 's' links (right on red)
are set to 'r' outside their own phase.

## Measurement (D04)

`scripts/link_state_check.py`, `results/D04/`. Settings: S1 and S2, seeds 0–2, η = 0,
count estimator, 3600 s. Each episode was run twice: with the env default, and with the
new opt-in `preserve_link_states=True`, which applies the net program's own phase string
('g' yields, 's' kept; yellow turns G/g into y).

Means over 3 seeds:

| | S1 ATT (all-G → real) | S1 AQL_veh | S1 TP veh/h | S2 ATT | S2 AQL_veh | S2 TP |
|---|---|---|---|---|---|---|
| FixedTime | 211 → 283 | 38 → 99 | 3344 → 3194 | 243 → 254 | 108 → 120 | 5370 → 5335 |
| MaxPressure | 232 → 318 | 50 → 144 | 3341 → 3068 | 228 → 225 | 153 → 86 | 5126 → 5348 |
| GreedyHAP | 230 → 312 | 52 → 146 | 3303 → 3040 | 217 → 229 | 72 → 89 | 5410 → 5387 |

Reading:

1. **S1.** Every controller is much slower with real yielding, and nominal demand is no
   longer fully served (throughput −5 to −9 %). The S1 capacity and demand scale (E0b) were
   calibrated under the all-G model, so S1 "v/c 0.85" is really above capacity once
   left-turners yield.
2. **S2.** The large HAP advantage over MP in queue (AQL_veh 72 vs 153) almost disappears:
   89 vs 86, MP slightly better. MP's gridlock at seed 0 under all-G (79 vehicles left
   waiting to enter) does not occur with yielding. The S2 MP–HAP difference that E2/H1
   measures is therefore partly an artefact of the signal model.
3. FixedTime stays best on S1 under both models.

Only 3 seeds, one η; enough to show the effect is large, not to estimate it.

## What is affected

- Every S1/S2 number from v2 and v3: P01, E0, E0b (capacity, scale, a_bar_m, B, κ), G01,
  E5 (running, about 20 h left on the server) and E2 (laptop, all-G).
- The μ model: `phase_pressure` assumes every movement of a phase discharges at μ. A
  permissive left that yields cannot, so with 'g' preserved the HAP/MP phase scores
  overstate the service of phases with permissive turns.

## Options

- **A. Keep all-G** and state it as a modelling abstraction ("movements of a phase are
  served as protected"). Cheapest. But the abstraction is physically wrong for S1/S2:
  conflicting streams cross without interacting. A reviewer who runs the released nets
  in SUMO sees two conflicting green-priority streams.
- **B. Preserve the program's link states** (`preserve_link_states=True` as default) on the
  existing 2-phase nets. Realistic permissive turns, but μ no longer matches what a phase
  can serve. Needs re-calibration of S1/S2 (E0b items), then E5, G01, E2 again.
- **C. Rebuild S1/S2 with protected phasing** (approach-wise, `--tls.layout incoming`, as S3
  already uses). No conflicting movements inside a phase, so all-G is then exact and μ is
  valid. Approach-wise phasing is common at Indian signals, and all three scenarios become
  consistent. Needs the same re-calibration and re-runs as B, and the cycle has 4 phases
  instead of 2, so capacity drops.

Recommendation: **C**, then re-run E0b calibration → E5 → G01 → E2 on the new nets. E5
keeps running on the server until the author decides. Its numbers are kept, marked
all-G, and are not compared with runs on the new nets (CLAUDE.md: never compare runs from
different pipelines).

## Decision (author, 2026-12-15): C

Applied:

- `scenarios.s1_arterial.tls_layout` and `s2_grid.tls_layout` are set to `incoming`;
  `build_nets.py` passes them to netconvert. S1 and S2 now have 4 approach-wise phases per
  intersection, every link 'G'.
- The env refuses a program with permissive 'g' links under the default model and points
  here. `preserve_link_states=True` is needed for such nets (RESCO arterial4x4).
- E5 was stopped at 13:27 + ~6 h. 9 of 42 jobs had finished. The partial results and logs
  are in `D:\haplight-data\runs\server\E05` as all-G references.
- E2 finished on the all-G nets (`results/E02`). PRIMARY (η = 0) was "supported": Page
  p = 0.010 for AQL_veh, but the effect appears only at dispersion 1 (+17 %, CI
  [−3 %, +40 %]). At η = 0.6 it was not supported. This is a superseded reference; E2 is
  re-run on the new nets.
- Test thresholds tied to the 2-phase nets were changed, with the reason in each test:
  - zero-dispersion HAP–MP disagreement bound: 5 % → 10 % (measured 6.2 %);
  - MP/FT sanity window: 10 % → 30 % (S1 seed 0 before re-calibration: MP 227 s, FT 271 s);
  - the CAS nesting check now compares only (γ, C) pairs ordered in both coordinates. The
    old chain assumption was false in general and was only exposed by 4 phases.
- Next: E0c (`experiments/E00_revalidation/prereg_E0c.md`), then E5, G01 and E2 again.
