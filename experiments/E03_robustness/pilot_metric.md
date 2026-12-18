# E3 metric pilot (D08): does heavy sensing noise strand demand?

Date: 2026-12-18. Tag `pilot-E03` before launch. Closes E3 open item 1 (metric for
deadlocked or stranded episodes). Pilot data is never used in a confirmatory test.

## Why

Completed-trip ATT ignores vehicles that wait outside the network or never finish. In
the G02 smoke run, a poor controller looked good on completed-trip delay while it
stranded demand. E3's primary outcome is the slope of relative ATT in η, so a method
that strands more traffic as η grows would get a flatter (better-looking) curve. This
pilot measures how large the effect is before E3's metric is fixed.

## Design

- Runner: `scripts/deadlock_pilot.py` (unchanged episode code; it now also records
  `att_ins`, ATT including SUMO insertion delay, `src/metrics.py`), condition `vc0.85`
  (the production demand; the runner checks the routes byte-for-byte), one fresh
  process per episode.
- Scenarios S2, S3 (E3's scenarios). Drivers: MaxPressure, GreedyHAP, GreedyHAP-SA,
  CABP (the classical methods that sense; FixedTime senses nothing).
- Sensing: η = 0; η ∈ {0.6, 1.0} under the synthetic kernel and under the YOLOv11-X
  kernel (`kernel_yolo.yaml`; the harsher measured arm, decision 0019). 5 conditions.
- Seeds 7100-7104 (new; disjoint from every confirmatory range). 200 episodes, laptop,
  6 workers. Output `D:\haplight-data\runs\D08_e3_metric_pilot\<condition>`.

## Rules (fixed before the data)

Per episode at η > 0, against the same (scenario, seed, driver) at η = 0:
- **stranded** if `unserved_end` > 0 where η = 0 had 0, or TP < 0.95 × TP(η = 0);
- **insertion gap** g = (att_ins − att) / att.

Outcome:
- **A.** No stranded episode, no deadlock, and median g ≤ 0.02 in every (scenario,
  condition, driver) cell: E3 keeps the plan's primary metric (relative ATT) and reports
  relative att_ins as a sensitivity.
- **B.** Otherwise: E3's primary metric is relative att_ins (finite for every episode,
  charges demand held at the entries). Vehicles still waiting to enter at the end are
  reported per cell (`unserved_end`) beside throughput, and a cell where they are more
  than 1 % of the cell's completed trips is flagged in the text.
- Either way deadlocks (decision 0014) are counted per cell with Wilson 95 % intervals;
  an episode that deadlocks keeps its att_ins in the slope.
The outcome goes into E3's prereg (open item 1); no decision record is needed unless B.

## Result (2026-12-19)

**Outcome A.** All 200 episodes ran (5 conditions × 2 scenarios × 4 drivers × 5 seeds).
Against η = 0 on the same (scenario, seed, driver):
- stranded episodes: 0 of 160; deadlocks: 0 of 200;
- median insertion gap g per cell: 0.0015–0.0017 on S2, 0.0056–0.0060 on S3 (largest
  single episode 0.0061), the same as at η = 0, so noise does not move it;
- S3 ends every episode with about 2.4 vehicles still waiting to enter, at η = 0 as well
  (end-of-horizon queueing at the boundary, not caused by noise; the rule compares
  against η = 0 and does not count it);
- relative ATT (η vs 0) of the classical methods stays within 0.987–1.039 across the
  grid points tried; relative att_ins agrees with it to the third decimal.

E3 therefore keeps relative ATT as its primary outcome and reports relative att_ins as a
sensitivity (prereg, "Deadlocked or stranded episodes"). Reproduce with
`uv run python experiments/E03_robustness/pilot_eval.py D:/haplight-data/runs/D08_e3_metric_pilot`.

Descriptive note, not a rule: the classical comparators lose little at η ≤ 1.0 under
either kernel at the production demand, so their slopes are near zero. H3's directional
test may then show no difference even if HAPLight-RL is as robust; the interval of Δ is
reported either way and the text reads it as such.
