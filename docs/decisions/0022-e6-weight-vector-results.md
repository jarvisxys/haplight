# 0022 — E6 results: weight vector and estimator (H5)

Date: 2026-12-19. E6 ran as pre-registered (`experiments/E06_weight_vector/prereg.md`, tag
`prereg-E06`, code 6d096bf) on the laptop: the calibration run, 24 GreedyHAP / MaxPressure /
FixedTime jobs (1,170 episodes, seeds 4000-4029) and the UVH-26 composition check. All jobs
returned 0. Output `D:\haplight-data\runs\E06`, tables in `E06/analysis`. Reproduce with
`uv run python experiments/E06_weight_vector/analysis.py <runs root>`.

The prereg fixes the response in advance: if area weights control better, the production
choice of HCM weights is reported as a cost and the config is **not** changed. This record
applies that rule. Nothing in `configs/default.yaml` changes.

## Part 1: error budget (5 seeds)

| scheme | ε_cal (seed mean, 95 % CI) | ν (seed mean, 95 % CI) | total (pooled) |
|---|---|---|---|
| HCM | 0.053 (0.034-0.073) | 0.042 (0.021-0.063) | 0.085 |
| area | 0 | 0.108 (0.096-0.121) | 0.108 |

The intervals separate on both quantities: ε is lower under area weights and ν lower under
HCM weights. **H5's trade-off is supported** under the prereg's criterion. The pooled totals
reproduce E0 exactly (0.085 vs 0.108).

*Addendum (2026-12-20, from `scripts/report.py`).* The table mixes seed means (ε, ν) with the
pooled total. The per-seed total is HCM 0.096 (0.079-0.112) vs area 0.108 (0.096-0.121): the
intervals overlap, so the paper does not claim a lower total under HCM. H5's verdict rests
on ε and ν separately, as the prereg defines it, and is unchanged. The paper table
(`e6_budget`) shows each quantity as pooled (seed mean [CI]).

## Part 2: control (GreedyHAP, primary η = 0.6)

Relative ATT difference, positive = first arm faster; median with BCa 95 % interval, Holm over
the six tests per η.

| scenario | weights: HCM vs area (area estimator) | verdict | estimator: count vs area (HCM weights) | verdict |
|---|---|---|---|---|
| S1 | −1.1 % (−1.9, −0.0) | equivalent | +1.2 % (+0.1, +2.0) | count better |
| S2 | −1.3 % (−1.9, −0.8) | equivalent | +2.9 % (+2.3, +3.5) | count better |
| S3 | −1.1 % (−2.1, −0.4) | area better | +1.1 % (+0.2, +2.1) | count better |

At η = 0 (secondary) the pattern is the same: weights S1 equivalent, S2 area better (−1.3 %),
S3 inconclusive; estimator S1 equivalent, S2 count better (+2.9 %), S3 inconclusive.

- **Weights.** Under the area estimator, area weights are about 1 % faster in every cell. The
  difference is inside the 2 % MPE in two of the three primary cells. On S3 the interval's
  lower end (−2.08 %) just crosses the MPE, so the verdict is "area better". Per the prereg,
  this is reported as a cost of the HCM choice of at most about 2 % ATT on S3.
- **Estimator.** Under HCM weights, the count estimator (per-class counts) is faster than the
  area estimator in every primary cell (1-3 %). The production arm (HCM weights, area
  estimator) is the slowest of the four GreedyHAP arms in 5 of 6 cells.
- **Interaction (descriptive).** The weights effect under the count estimator minus that under
  the area estimator is positive in all six cells (median +1.0 % to +2.9 %). Under exact
  per-class counts, HCM weights control better. Under area sensing, their estimator error costs
  more than the control gain. Part 2 therefore shows H5's trade-off in control terms as well:
  area weights suit the estimator, HCM weights suit the control law.
- **Failures.** No deadlock in any of the 1,170 episodes. At most one episode per S3 contrast
  fell below 95 % of MaxPressure's throughput on its seed, and it took the worst rank. S3 has
  unserved demand at the end of every episode for every controller, FixedTime included. This
  is the known insertion backlog (D08), not a failure.
- **Consistency checks.**
  - At η = 0 the two estimators give identical GreedyHAP results under area weights, as they
    should (both are exact).
  - MaxPressure is identical across estimators at η = 0 (no noise draws).
  - FixedTime beats every adaptive controller on S3 (ATT 331 vs 399-412 s). This matches the
    S3 finding already recorded for E1.

## UVH-26 composition proxy

UVH-26 validation ground truth, 4,499 frames with at least 5 vehicles. The ratio is
`a_bar(frame composition) / a_bar(pooled composition)`.

| scheme | ε at P1/P99 | ε at P5/P95 (bootstrap 95 % CI) |
|---|---|---|
| HCM | 0.385 | 0.316 (0.293-0.349) |
| area | 0 | 0 |

- Real Bengaluru frames vary in composition far more than the simulated queues: 0.32-0.39
  here vs 0.05 in the simulated calibration. The P1 end is a pure two-wheeler frame, which is
  why its bootstrap interval is a single point.
- A frame of 5+ vehicles is more dispersed than a lane queue of 10-20, so this is an upper-side
  proxy, not a measured lane ε.
- **Corrected the same day (E8 drafting):** the comparison with the simulated fleet should
  use the realised demand mix, not the config shares. With composition dispersion 0.5, every OD
  mixes the config shares with a local or arterial archetype. Flow-weighted, the realised mix
  is two-wheelers 47.7 % (S2) and 51.3 % (S3), cars 29 % / 28 %, autos 9 %, buses 7.8 % /
  6.6 %, trucks 6.2 % / 5.4 % (`experiments/E08_sensitivity/realised_mix.py`).
  - Against UVH-26 (two-wheelers 48.7 %, cars 21.5 %, autos 16.5 %, buses 3.7 %, trucks
    9.6 %), the two-wheeler share is close.
  - The simulation has more cars and buses and fewer autos and trucks.

## What changes in the paper (after the experiments, not now)

1. H5 is reported as supported on both the error budget and the control interaction. The
   production HCM choice carries a cost of about 1 % ATT under area sensing, at most about
   2 % on S3. That cost is stated as such, not hidden in the MPE.
2. Under HCM weights, per-class counting (the count estimator; the YOLO arm of decision
   0019) beats area-based sensing by 1-3 % ATT. The sensing section says this.
3. The certified-guarantee section reports ε for both compositions, the simulated one (0.05)
   and the UVH-26 proxy (0.32-0.39 under HCM, 0 under area). The bound under HCM weights is
   much looser on real compositions.
4. E8 includes a fleet-composition arm at the UVH-26 shares (the E8 draft defines it on the
   realised mix).
5. HAPLight-RL is not in E6 (prereg). The paper states that E6's control result is about the
   HAP pressure term under GreedyHAP.

## Code change after the run

`analysis.py` listed FixedTime twice in the η = 0 rows of the descriptive table (once from
the arm grouping, once from the FixedTime append). Fixed: append only when the arm grouping
lacks it. The tests and verdicts are unchanged, because the bootstrap draws happen before the
table step.
