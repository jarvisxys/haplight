# 0020 — E5r: the E1 operating point (C = 6) and the iteration budget

Date: 2026-12-16. Status: operating point recorded by the pre-registered rule; the iteration
budget rule is fixed in this record before it is computed (section 3). Context:
`experiments/E05_cas_grid/prereg.md` (tag `prereg-E05C-r2`), decisions 0004, 0012-0014.
Data: `D:\haplight-data\runs\server\E05r` (42 runs, code revision 1db5a6a),
`e05_report.json` written by `experiments/E05_cas_grid/analysis.py`.

## 1. Runs

All 42 runs (7 arms x S1, S2 x training seeds 0-2) trained for the full 40 iterations.
Three of them, all **S1 training seed 2** (C = 0, 6, 12), ended with exit code 3 from
`scripts/train.py`'s training-health guard: after iteration 40 it found the η = 0 return
"robustly declining" (Theil-Sen CI below zero) and stopped before the chained evaluation.
The guard runs after the last iteration and after the checkpoint is saved, so these runs
lost no training; their final η = 0 returns (-510, -505, -468) are at or above the η = 0
reference (-511). The prereg has no exclusion rule and says to evaluate the final
checkpoint, so the three checkpoints were evaluated with the job list's own command on the
same code snapshot (server session `e05r_eval`, 2026-12-16) and are included.

## 2. Operating point (pre-registered rule)

| arm | score (s) | eligible | S1 η0 ΔFT/ΔGH | S1 η.6 ΔFT/ΔGH | S2 η0 ΔFT/ΔGH | S2 η.6 ΔFT/ΔGH |
|---|---|---|---|---|---|---|
| C = 0 | -0.77 | yes | +13.2 / +0.0 | +12.2 / +0.0 | +107.2 / -0.7 | +105.6 / -0.8 |
| C = 3 | +1.71 | yes | +15.8 / +1.7 | +15.6 / +1.9 | +113.0 / +6.5 | +111.0 / +4.4 |
| **C = 6** | **+4.21** | yes | +18.4 / +4.5 | +17.1 / +4.2 | +117.5 / +10.5 | +118.9 / +11.4 |
| C = 12 | +4.78 | yes | +18.1 / +4.8 | +18.9 / +6.1 | +126.1 / +19.3 | +125.5 / +19.5 |
| C = 25 | +4.94 | yes | +18.6 / +4.9 | +20.3 / +6.3 | +134.4 / +27.7 | +132.3 / +25.7 |
| C = 50 | +9.96 | yes | +23.5 / +10.4 | +23.9 / +10.0 | +137.0 / +31.2 | +135.9 / +28.8 |
| none | +5.03 | never | +21.2 / +5.9 | +20.2 / +5.0 | +136.3 / +30.3 | +134.4 / +28.5 |

Δ = median paired ATT difference in seconds over 60 pairs (positive = RL faster). Score =
worst cell's Δ against that cell's reference baseline (GreedyHAP in all four cells).

- **Safety:** no RL gridlock (insertion backlog at the end) in any arm or cell; FixedTime
  has 18 of 60 on S1 in both η cells, GreedyHAP none. No deadlock (decision 0014) for any
  controller. Every CAS arm is eligible.
- **Choice:** best score +9.96 s (C = 50); MPE = 2 % of the smallest reference median ATT =
  5.94 s; arms within it: C = 6, 12, 25, 50; smallest C: **C = 6**, the provisional default.
- **C = 6 beats both classical baselines in every cell** (score > 0), so mean ATT is a
  claim the paper can make on S1 and S2 at this operating point, beside robustness, safety
  and the certificate (decision 0004).
- Larger C is better almost monotonically, and C = 50 scores higher than the
  unconstrained `none` arm (+9.96 vs +5.03), so the certificate costs no measurable ATT at
  C = 50.

**Sensitivity (reported only, not part of the rule).** Dropping S1 training seed 2 from
every arm (the seed with the three guard stops) changes the choice to **C = 50**: scores
become C = 6 +3.35, C = 12 +4.17, C = 25 +2.89, C = 50 +10.89, so only C = 50 is within the
MPE of the best. The operating point therefore rests on one training seed's weight in the
tie band; the tie-break towards the smallest C (stronger certificate) is what keeps C = 6.
The prereg's own safeguard applies: if E1's budget exceeds 40 iterations, C = 6 and its
grid neighbours (C = 3, 12) are re-checked at the E1 budget on the same validation seeds
before E1's test evaluation. C = 50 is not a neighbour; the author added it to the
re-check (2026-12-16, E5 prereg amendment 3).

## 3. Iteration budget (rule fixed here before computing)

The plan fixes the shared budget at max(40, 2.5 x post-fix knee) but does not define the
knee. Definition, applied to the training curves (`train_log.csv`, column `mean_return`,
the training objective at η ~ U[0, 0.6]) of the chosen arm's 6 runs (S1, S2 x seeds 0-2):

1. m_t = mean of `mean_return` over iterations t-4..t (t = 4..39).
2. Start S = m_4; plateau P = m_39 (iterations 35-39).
3. If P <= S, the run has no learning to locate: knee = 0.
4. Otherwise knee = the first t >= 4 with m_t >= S + 0.9 (P - S).
5. Budget knee = the median of the 6 runs' knees; budget = max(40, ceil(2.5 x knee)).
6. If the median run is still rising at iteration 39 (Theil-Sen slope of `mean_return`
   over iterations 30-39 with a 95 % CI above zero), the knee is censored by the 40
   iterations; this is reported and the budget goes to the author.

All arms' knees are reported for context; only the chosen arm's set the budget.

**Result (computed after commit 108736e).** Knees of the C = 6 runs (S1 seeds 0-2, S2 seeds
0-2): 18, 17, 11, 16, 14, 21; median **16.5**, so the budget is max(40, ceil(41.25)) =
**42 iterations**. No run is censored: every tail slope's 95 % CI includes zero. Other arms'
median knees, for context only: C = 0: 0, C = 3: 16, C = 12: 22.5, C = 25: 20, C = 50: 22,
none: 15.5.

## 4. Re-check at 42 iterations (E5 amendments 2 and 3)

Fresh 42-iteration runs of C = 3, 6, 12 and 50 (S1, S2 x training seeds 0-2; 24 runs,
code snapshot 2010ac0, outputs `runs/E05k`, report `e05k_report.json`). All 24 exited 0;
none hit the eta = 0 trend guard. Evaluated as E5r (validation seeds 100-119,
η ∈ {0, 0.6}).

| Arm | Score (s) | S1 η0 dFT/dGH | S1 η0.6 | S2 η0 | S2 η0.6 |
|---|---|---|---|---|---|
| C = 3 | +2.57 | +16.6 / +3.7 | +15.8 / +2.6 | +111.6 / +5.2 | +111.7 / +4.4 |
| C = 6 | +4.37 | +19.8 / +4.4 | +17.5 / +4.7 | +116.3 / +10.5 | +117.7 / +9.3 |
| C = 12 | +5.87 | +20.5 / +6.4 | +19.5 / +5.9 | +122.5 / +17.3 | +124.2 / +17.6 |
| C = 50 | +6.95 | +22.7 / +7.6 | +20.5 / +7.0 | +138.3 / +30.9 | +137.4 / +30.6 |

All four arms are eligible. No RL gridlock or deadlock in any cell. FixedTime has 18/60
gridlocked episodes on S1, as in E5r. **Confirmation rule:** C = 50 has the best score, but
its lead over C = 6 (2.58 s) is below the MPE (5.94 s), so **C = 6 is confirmed** as E1's
operating point. C = 6 again beats FixedTime and GreedyHAP in every cell.

The score rises with C in both E5r and the re-check. The gaps between neighbouring arms are
within the MPE on the worst cell, but on S2 the gap to GreedyHAP grows from +10 s (C = 6)
to +31 s (C = 50). The paper reports C = 6 as the pre-registered choice and the C trend as
a sensitivity result. It does not claim that C = 6 is the best slack.

**Budget sensitivity (reported, not a rule input).** The budget was fixed in section 3 from
E5r, and amendment 2 re-checks C only. The same knee rule, applied to the re-check's C = 6
runs over their first 40 iterations, gives knees 14, 33, 25, 18, 14, 23 (median 20.5, which
would mean 52 iterations). No run is censored. Over all 42 iterations the median is 21.5.
So the knee is noisy across training seeds (S1 seed 1: 17 in E5r, 33 here). The training
curves are flat at the end of every C = 6 run: no tail slope has a CI above zero over
iterations 30-39 or 32-41. That supports the plateau assumption behind 42. **E1 uses 42**
by the pre-registered rule. The author may raise it to 52 (about 24 % more E1 training
compute) before the E1 tag.

**How often the policy has a choice (reported, from the re-check's training logs).** At C = 6 the
CAS holds 1.25 phases on average late in training (iterations 32-41), and a single phase in
86 % of decisions, on both S1 and S2. So the learned policy chooses in about 14 % of
decisions and follows greedy HAP-SA otherwise. At C = 12 the singleton rate is 76 %; at
C = 50, 59-61 % (mean set size 2.1). This fits the score rising with C, and the paper reports
it beside the C trend. The E1 smoke on S3 gives the same picture at C = 6 (set size 1.20,
singleton 86 % in iteration 0).

