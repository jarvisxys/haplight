# E2 — H1 dose-response on S2 (pre-registration)

Committed and tagged `prereg-E02` before the full run. One smoke run (600 s episodes, levels
0 and 1, one seed) only checked the script.

## Hypothesis (plan H1)

The HAP-over-MP advantage (AQL in vehicle and weighted units, spillback time) grows with
composition dispersion and is zero at zero dispersion. A null result is reported as a
boundary of the contribution, not hidden.

## Design

- Script `scripts/h1_dose_response.py`; analysis `experiments/E02_h1_dose_response/analysis.py`,
  committed with this file. One fresh process per episode (`chunksize=1`, decision 0008).
- S2 (4×4 grid) built by `scripts/build_nets.py` at composition dispersion
  d ∈ {0, 0.25, 0.5, 0.75, 1} and the nominal demand scale (v/c ≈ 0.85). Dispersion changes
  only the class mix of each OD flow, not the number of vehicles. S3 is added when it is
  rebuilt, under the same rule.
- Controllers: MaxPressure, GreedyHAP, and FixedTime (lane Webster on each level's true
  movement demand; co-primary baseline, decision 0004).
- Count estimator. At η = 0 each controller therefore sees the exact stopped queue, and
  GreedyHAP differs from MaxPressure only by the class weights ρ. This isolates H1 from the
  area estimator, whose per-movement ā_m is calibrated at d = 0.5 only; estimator effects
  are E6's question. η = 0.6 is run with the same estimator as a secondary condition.
- Seeds 8000–8019 (n = 20 paired per level), the same seeds at every level and for every
  controller. Full 3600 s episodes. 600 episodes.
- Configuration `configs/default.yaml` at the tagged revision. AQL counts each stopped vehicle
  once (decision 0007).

## Measures

Per (η, d, seed): the relative HAP advantage r = (Q_MP − Q_HAP) / Q_MP for
Q = AQL in vehicles (`aql_veh`) and AQL in weight units (`aql`). Positive r favours HAP.

## Primary test (η = 0)

For each unit separately:

1. Trend: Page's L test, seeds as blocks, levels in increasing d as the predicted order
   (one-sided, increasing). The two units' p-values are Holm-corrected together, α = 0.05.
2. Zero at zero dispersion: median r at d = 0 with a BCa 95 % CI (10 000 resamples,
   seed 0). "Zero" means the CI lies inside ±MPE_AQL (`evaluation.mpe_aql_relative`, 5 %).

**H1 is supported** if, in both units, the trend is significant after Holm and the d = 0
CI lies inside ±5 %. **Partly supported** if this holds in one unit only (the unit is named).
Otherwise **not supported**, reported as a boundary result.

## Reported, not part of the rule

- Median r with BCa CIs at every level; Spearman ρ between d and r over all (seed, level)
  pairs.
- Spillback (upstream-blocked time against visible storage, decision 0005) and gridlock per
  controller and level. At nominal demand spillback is expected to be rare; if it is zero in
  every episode, the spillback part of H1 is reported as untestable at this demand.
- Relative ATT and PWD differences HAP vs MP.
- FixedTime: median AQL (both units) and ATT per level, and the paired HAP-vs-FixedTime
  relative differences with BCa CIs.
- The same tests at η = 0.6.

## Amendment: re-run on the protected S2 net (2026-12-15, before the re-run's launch)

Decision 0012 (author's option C) rebuilt S2 with protected approach-wise phasing; decision
0013 set its new capacity and nominal demand scale (1.1288). The first E2 run (all-'G'
2-phase net, `results/E02/`) is kept as a superseded reference and is not compared with the
re-run. The re-run uses this prereg unchanged (levels, controllers, count estimator, seeds,
η, analysis), on the college server (`jobs_r2.tsv`, output `runs/E02r/`), tag
`prereg-E02-r2`. It does not depend on E0c stage 2: the count estimator uses no ā_m, and
the storage reference for spillback is geometric.
