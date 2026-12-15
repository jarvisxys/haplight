# 0003 — P01 CAS pilot outcome: gate passes, operating point C = 6, with caveats

Date: 2026-12-15. Pre-registration: `experiments/P01_cas_pilot/prereg.md` (tag `prereg-P01`);
analysis `experiments/P01_cas_pilot/analysis.py` (committed before results). Runs and
evaluations: `D:\haplight-data\runs\server\P01\` (9 checkpoints, `evaluation.json`,
`p01_report.json`, server logs in `logs\`). Code at `1e58eaf` on the server.

## Pre-registered result (η = 0.6, paired on validation seeds 100–119, 3 training seeds)

| Arm | Pooled median ATT gain vs GreedyHAP | BCa 95 % | Seeds > 0 | Gridlock RL / GreedyHAP (of 60) |
|---|---|---|---|---|
| CAS C = 6 | +5.3 s (2.2 %) | [+2.8, +8.0] | 3/3 | 1 / 9 |
| CAS C = 25 | +7.8 s (3.2 %) | [+6.0, +9.5] | 3/3 | 4 / 9 |
| Unconstrained | +7.1 s (2.9 %) | [+4.3, +10.3] | 3/3 | 5 / 9 |

(GreedyHAP's 9 is its 3 gridlocked seeds out of 20, counted once per training seed.)

- Rule 1: the CAS arms differ by 2.55 s < MPE 4.91 s, so the smaller C wins: **C = 6**.
- Rule 2: **gate "pilot beats greedy HAP" passes** (+5.3 s pooled, 3/3 seeds positive).
- Rule 3 (H4 preview, descriptive): CAS C = 6 vs unconstrained, −1.8 s median ATT (inside the
  MPE) and 1 vs 5 gridlocks, the direction H4 predicts.

## Context the rules do not capture (for the author)

Medians over all evaluation episodes (baselines repeated over the 9 evaluations):

| Controller | ATT η=0 | ATT η=0.6 | Gridlock η=0 / η=0.6 (per 20 seeds) |
|---|---|---|---|
| FixedTime | 239.3 | 239.3 | 0 / 0 |
| MaxPressure | 241.8 | 242.3 | 1 / 0 |
| GreedyHAP (= GreedyHAP-SA) | 240.9 | 245.6 | 0 / 3 |
| RL CAS C = 6 | 239.3 | 237.5 | — |
| RL CAS C = 25 | 233.4 | 237.0 | — |
| RL unconstrained | 235.3 | 235.9 | — |

1. **FixedTime is the hard baseline on S1.** Against FixedTime, CAS C = 6 gains 0.0 s (η = 0) and
   1.8 s (η = 0.6), both under the 2 % MPE. Much of "beats greedy" is greedy HAP's fragility
   under sensing noise (3/20 gridlocks at η = 0.6, none at η = 0). v2's P5-5 table showed the
   same pattern (FixedTime 237.8 vs greedy 239.2 at η = 0).
2. **At η = 0, C = 25 is clearly better than C = 6** (233.4 vs 239.3, a 2.5 % difference). Rule 1
   looked only at η = 0.6, as pre-registered. E5 should choose C on both η values (or on the
   η ~ U[0, 0.6] training distribution), on validation seeds.
3. **Freedom actually used.** At the end of training CAS left a single phase in 89 % (C = 6) and
   68 % (C = 25) of all decisions, so C = 6 is close to greedy-with-switching-discipline.
4. The pilot is S1 only, 40 iterations, 3 training seeds; numbers are not for the paper.

## Decision

- `rl.cas.C` becomes 6.0 (rule 1). Still provisional for E1/E5.
- Proceeding to E1 is allowed by the gate. Recommended before E1: (a) the E5 C-grid should
  evaluate at both η values and include FixedTime in the selection criterion; (b) report every
  RL-vs-baseline comparison against FixedTime as well as greedy HAP, since FixedTime is the
  strongest classical controller on S1; (c) E0 (re-validation) should run first, because the
  storage threshold and the calibrations feed every E1 number.
