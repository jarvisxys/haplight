# E6 — Weight vector (H5): pre-registration DRAFT

Status: **draft**, not tagged. Becomes `prereg.md` (tag `prereg-E06`) after the smoke run and
before any E6 episode. E6 needs no trained policy, so it can run before or beside E1.
Plan reference: H5 ("area is better for the estimator, HCM for A5"; C1/C2 with ≥ 5 seeds plus
UVH-26; ε + ν with CIs; control performance in a 2 × 2 of weights × estimator), E6. Fixed-time
control is a co-primary reference in every table (author, 2026-12-15).

## Question

Space-equivalency weights trade two errors against each other. Under area weights
(ρ_v = a_v / a_c) the area estimator is exact (ε = 0, Lemma 1), but saturation flow in area
units depends on composition (A5 violated by ν). Under Indo-HCM weights (production,
`fleet.weight_scheme: hcm`) saturation flow is nearly composition-invariant, but the area
estimator is lossy. H5 says the trade-off is real; E6 measures both sides and asks which
weight vector controls traffic better.

## Part 1: the error budget (measurement)

- `scripts/calibrate.py --seeds 0 1 2 3 4` at the E6 snapshot (standalone saturated-approach
  runs; independent of the network, signal model and controllers). Per scheme: calibrated
  estimator error ε_cal (C1), A5 violation ν (C2: largest relative deviation of the weighted
  discharge from its mean over the two-wheeler sweep), total ε_cal + ν, as `calibrate.py`
  defines them. Pooled values as the script reports them, plus the same quantities per seed
  with the mean and a t 95 % interval over the 5 seeds.
- Reference (E0, tag `prereg-E00`, `D:\haplight-data\runs\server\e0\c1c2`): HCM ε_cal 0.052,
  ν 0.033, total 0.085; area ε 0, ν 0.108, total 0.108. The re-run checks these under the
  current code; a difference is reported, not reconciled.
- UVH-26: ⟨open item 1⟩ ε* of the Lemma 1 bound evaluated on UVH-26's annotated class shares
  (computed, no simulation), as the real-composition counterpart of the simulated fleet.

Prediction from the budget (stated before the data): HCM loses less capacity in total, so
GreedyHAP under HCM weights should be no worse than under area weights.

## Part 2: control performance (2 × 2)

- **Implementation:** `make_jobs.py` (`jobs.tsv`, `manifest.json`), `analysis.py <runs root>`
  (`e06_budget`, `e06_budget_verdict`, `e06_tests`, `e06_interaction`, `e06_table`), tests
  `tests/test_e06_analysis.py`.
- **Arms:** weights {HCM, area} × queue estimator {count, area}, controller GreedyHAP (the
  policy-free HAP controller: the weights enter both its queue estimate and its pressure).
  Area weights via `experiments/E06_weight_vector/weights_area.yaml`; the estimator via
  `scripts/deadlock_pilot.py --estimator`. Under area weights the HCM-fitted per-movement
  a_bar files are not applied (`src/env.py`, test `tests/test_area_scheme_abar.py`), so the
  area estimator is exact up to sensing noise.
- **References:** MaxPressure reads only sensed vehicle counts (`counts_hat`); its logic is
  weight-free (identical ATT under both schemes in the smoke run). The area estimator draws
  from the same sensing random stream, though, so MaxPressure's noise realisation depends
  on the estimator (310.1 s vs 306.5 s on the same seed in the smoke run). It therefore runs
  under each estimator (HCM weights) and is the stranded-demand anchor for the arms with that
  estimator. FixedTime (Webster, peak, senses nothing) once per scenario. For the same
  reason the *estimator* contrast compares different noise realisations of the same seed;
  this adds variance, not bias, and the paired design still holds the demand fixed.
- **HAPLight-RL is not in E6.** A policy trained under HCM weights sees other inputs under
  area weights, and four retrained policies per scenario are outside the budget. The paper
  states this; E6's control result is about the HAP pressure itself.
- **Scenarios:** S1, S2, S3, production demand `vc0.85`. **Sensing:** η ∈ {0, 0.6}; η = 0
  isolates the estimator error (the count estimator is exact at η = 0 under both weights,
  the area estimator only under area weights), η = 0.6 adds the noise E1 uses (primary).
- **Seeds:** 4000–4029 (n = 30, used by no other experiment), the same seeds in every arm
  (paired demand). One fresh process per episode, `maxtasksperchild=1`, `chunksize=1`.
- **Episodes:** per scenario and η: 4 GreedyHAP arms + 2 MaxPressure = 6 × 30 = 180; FixedTime
  30 per scenario. Total 3 × (2 × 180 + 30) = 1,170 in 24 jobs, plus the calibration run
  (laptop, about 6–7 h, or server).
- **Smoke (2026-12-19, laptop):** S2, seed 7200, η = 0.6, all four arms with GreedyHAP and
  MaxPressure: every episode ran, no deadlock; `weight_scheme`, `estimator`, `pwd` and
  per-class AWT are written per episode (`scripts/deadlock_pilot.py`).

## Outcomes

Only weight-free metrics compare across weight schemes: `aql` is in active weight units and is
not used. **Primary:** ATT. **Secondary:** AQL in vehicles (`aql_veh`), PWD, throughput,
two-wheeler AWT; deadlock and unserved-demand counts with Wilson 95 % intervals (decision
0014).

## Analysis

Per (scenario, η), paired on seed; failed episode (deadlock, or throughput below 95 % of
MaxPressure's on the same seed, η and estimator; E1's rule) takes the worst rank, both failed
dropped.

1. **Primary contrasts** (two, per scenario):
   - *weights*: GreedyHAP(HCM, area estimator) vs GreedyHAP(area, area estimator), the
     production arm against the exact-estimator arm;
   - *estimator*: GreedyHAP(HCM, count) vs GreedyHAP(HCM, area).
   d = ATT(second) − ATT(first) relative to ATT(second); two-sided Wilcoxon signed-rank,
   rank-biserial r, median relative difference with a BCa 95 % interval (one group: no
   training seeds). Holm over the 6 tests (2 contrasts × 3 scenarios) within each η; η = 0.6
   is primary.
2. **Verdict per contrast** (MPE = `evaluation.mpe_att_relative`, 2 %): "equivalent" if the
   interval lies inside ±MPE (checked first: a significant but negligible difference is not
   a direction); otherwise "first better" if Holm p < α and the interval lies above 0,
   "second better" if Holm p < α and it lies below 0, else "inconclusive".
3. **Interaction** (descriptive): the weights effect under the count estimator minus that
   under the area estimator, with a percentile bootstrap interval.
4. **Table:** the 2 × 2 of median ATT per scenario and η, with MaxPressure and FixedTime rows.

## Interpretation fixed in advance

- H5's trade-off is supported if part 1 shows ε lower under area and ν lower under HCM (both
  intervals separated), whatever part 2 shows.
- If part 2 finds "second better" for the weights contrast (area weights control better),
  the production choice of HCM weights is reported as a cost and recorded in a decision
  record; the config is not changed after the fact.

## Open items

1. UVH-26 class shares for the real-composition ε* (needs the annotated class counts from the
   UVH-26 pipeline; descriptive only).
2. Whether GreedyHAP-SA is added as a second controller (doubles the GreedyHAP episodes).
