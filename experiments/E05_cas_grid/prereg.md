# E5a — CAS slack grid and the E1 operating point (pre-registration)

Written and committed 2026-12-15, before launch (decision 0004). Tag `prereg-E05C` is set when
the runs start, which is after decision record 0005 (E0) has been applied, so the grid runs on
the post-E0 configuration. The configuration hash at launch is recorded in every run's metadata.
This is the (γ, C) part of plan experiment E5. Its only decision is the CAS operating point for
E1. It is not a test of H2–H4.

## Design

- Scenarios S1 (`nets/arterial5`) and S2 (`nets/grid4x4`). S3 is not built yet; if E1 later
  adds S3, it uses the operating point chosen here and the record says so.
- Arms, all `--action-set cas` with γ = 0 (decision 0001: γ is inert on S1/S2):
  C ∈ {0, 3, 6, 12, 25, 50} (`experiments/E05_cas_grid/cas_c<C>.yaml`), plus `none`
  (`--action-set none`, g_min mask only) as the unconstrained reference.
- Training: `scripts/train.py`, 40 iterations, 8 parallel episodes per iteration, η ~ U[0, 0.6],
  training seeds 0, 1, 2; everything else from `configs/default.yaml`.
  7 arms × 2 scenarios × 3 seeds = 42 runs. College server, libsumo, one code revision.
- Evaluation: final checkpoint with `scripts/evaluate_policy.py` and the matching
  `--action-set`/`--override`; validation seeds 100–119 (disjoint from test seeds and from
  every calibration and diagnostic range); η ∈ {0, 0.6}. Controllers: FixedTime, MaxPressure,
  GreedyHAP, GreedyHAP-SA (CAS arms) and HAPLight-RL. Paired on (validation seed, η).

## Outcomes

A cell is one (scenario, η) pair; there are 4. For each arm and cell, pooled over the 3 training
seeds × 20 validation seeds = 60 pairs:

- Δ_FT and Δ_GH: median paired ATT difference against FixedTime and against GreedyHAP
  (positive = RL better), each with a BCa 95 % CI.
- Gridlock: RL count out of 60, and the baselines' counts on the same 60 pairs.
- Reference baseline of a cell: whichever of FixedTime and GreedyHAP has the lower median ATT
  on that cell's validation episodes. Δ_ref is the arm's paired difference against it.
- Secondary: AQL, throughput, the CAS single-phase rate from training logs.

## Decision rule for the E1 operating point (fixed now; `analysis.py`)

1. **Safety (eligibility).** A CAS arm is eligible if, in every cell, its gridlock count is at
   most the lower of FixedTime's and GreedyHAP's counts on the same 60 pairs, plus 3 (5 % of 60).
   This treats both baselines symmetrically. The tolerance was set knowing P01's counts (1–5 of
   60 per arm), so that one or two events are not decisive at n = 60. `none` is never eligible:
   it carries no certificate.
2. **Score.** Score(arm) = min over the 4 cells of Δ_ref, the worst-case gain over the stronger
   classical baseline.
3. **Choice.** Among eligible arms, take the highest score. Arms whose score is within the MPE of
   the best are tied. The MPE is 2 % of the reference baseline's median ATT, using the smallest
   such value over the 4 cells. Among tied arms, choose the **smallest C**, the stronger
   certificate.
4. **If no CAS arm is eligible**, the arm with the fewest total gridlocks is chosen, with Score
   as the tie-break. No E1 tuning follows; a decision record diagnoses why first.
5. **Reporting regardless of the rule.** The record reports the full frontier: Δ_FT, Δ_GH and
   gridlock against C in every cell, the `none` reference, and whether the chosen arm's score
   is > 0, i.e. whether it beats both classical baselines in every cell. A score ≤ 0 is
   reported as such. The paper then frames that scenario through robustness, safety and the
   certificate (decision 0004), not mean ATT.
6. C stays an absolute pressure value shared by S1 and S2. The per-scenario optima are reported
   but not used.

## Known limitations recorded before launch

- 40 iterations (the plan's pilot length); the E1 budget is max(40, 2.5 × post-fix knee), so the
  ranking at the E1 budget may differ. If E1's budget exceeds 40, the chosen arm and its two
  grid neighbours are re-checked at the E1 budget on the same validation seeds before E1's test
  evaluation.
- The C = 0 arm leaves the policy a choice only at pressure ties (decision 0001). It anchors
  the frontier at greedy storage-aware HAP.
- Storage-aware pressure follows decision 0005 (E0 rule R5). If θ is re-based there, the CAS
  uses the corrected occupancy, and P01 is not compared with this grid.

## Amendment: re-run on the protected nets (2026-12-15, before the re-run's launch)

Decision 0012 (author's option C) rebuilt S1 and S2 with protected approach-wise phasing, and
decision 0013 recalibrated them (E0c). The 9 runs completed under tag `prereg-E05C` were on
the all-'G' 2-phase nets; they are kept under `runs/E05` as superseded references and are not
pooled with or compared against the re-run. The re-run uses this prereg unchanged (arms,
seeds, budget, validation seeds, decision rule), with job names `e05r_*` and outputs under
`runs/E05r` (`make_jobs.py`). It launches after decision 0013 is complete, on one code
revision recorded in every run; tag `prereg-E05C-r2`.

Also before the re-run's launch (decision 0014, author): "FixedTime" is Webster on each
movement's peak-period flow (`fixed_time.design_flow: peak`), so the reference baseline and
the eligibility bound use that plan. The gridlock count in the rule is unchanged (episodes
ending with vehicles waiting to enter); the evaluation also records `deadlock` (no trip
completed in the last 300 s with vehicles in the network) and `unserved_end`, and the E5
record reports them beside it.

## Amendment 2: re-check at the E1 budget (2026-12-16, before the re-check's launch)

Decision 0020 applied the rule to E5r: **C = 6**. It also fixed the knee definition and
computed the shared iteration budget: max(40, ceil(2.5 x 16.5)) = **42 iterations**. Since
42 > 40, the limitation recorded above applies: C = 6 and its grid neighbours C = 3 and
C = 12 are re-checked at 42 iterations before E1's test evaluation.

- Runs: fresh training at 42 iterations (resuming would overwrite the E5r checkpoints),
  arms C = 3, 6, 12, S1 and S2, training seeds 0, 1, 2 (18 runs), evaluated exactly as E5r
  (validation seeds 100-119, η ∈ {0, 0.6}). Jobs `e05k_*` from
  `make_jobs.py --iterations 42 --arms cas_c3 cas_c6 cas_c12 --name e05k --out-file
  jobs_recheck.tsv`; outputs `runs/E05k`. One code revision, recorded in every run.
- **Confirmation rule** (`analysis.py ... --arms cas_c3 cas_c6 cas_c12 --keep cas_c6`):
  C = 6 stays unless, at 42 iterations, it is not eligible (rule 1) or another re-checked
  arm's score exceeds C = 6's by more than the MPE (rule 3's MPE, computed on the re-check's
  cells); then the best-scoring eligible re-checked arm is chosen, through a decision record.
  Re-applying rule 3 to the three arms alone is not used: its tie band would be measured
  from the best of three instead of from the grid's best, and on the 40-iteration data it
  picks C = 3, which the full grid did not tie with C = 6's best.
- C = 50 (the 40-iteration grid's best score, and the choice if S1 seed 2 is dropped;
  decision 0020) is not a neighbour and is not re-checked unless the author adds it.

## Amendment 3: C = 50 joins the re-check (2026-12-16, author; before any re-check result)

The author added C = 50 to the re-check ("yes add C = 50 to the re-check"), because the
choice of C = 6 rests on one training seed (decision 0020). Six more runs, same settings
(`make_jobs.py --iterations 42 --arms cas_c50 --name e05k --out-file
jobs_recheck_c50.tsv`, outputs `runs/E05k/cas_c50`), on the same code snapshot as the other
18 (2010ac0), started while those run; none of them had finished. The confirmation rule is
unchanged and now covers four arms: `analysis.py <E05k> --arms cas_c3 cas_c6 cas_c12 cas_c50
--keep cas_c6`. C = 6 stays unless it is not eligible or one of C = 3, 12, 50 beats its
score by more than the MPE; then the best-scoring eligible arm goes to E1 through a decision
record.
