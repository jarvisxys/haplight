# E3 — Sensing robustness (H3): pre-registration

Status: **registered 2026-12-20** (tag `prereg-E03`): E1's job layout and `manifest.json` exist,
the UVH-26 kernel decisions are written (0017, 0019) and the open items below are closed. No
E1 result had been seen (E1's main stage was still training). Plan reference: H3, E3, C5. Fixed-time control is a co-primary reference in every table
(author, 2026-12-15).

## Hypothesis

H3: HAPLight-RL (CAS) degrades more slowly with η than the count- and area-based methods it
is compared with, including η ∈ {0.8, 1.0} (outside its training range η ~ U[0, 0.6]) and the
UVH-26 real-calibrated condition (a sensing kernel it never saw in training).

## Design

- **Scenarios:** S2 (grid4x4) and S3 (omr4). Cut order if over budget: S2 only (plan).
- **Sensing conditions:** three kernels × η ∈ `sensing.eval_eta_grid` {0, 0.2, 0.4, 0.6, 0.8, 1.0}.
  - *synthetic*: the default model (misclassification θmax·η, dropout q_max·η, area noise,
    per-movement catchment bias).
  - *real-calibrated*: `sensing.kernel: empirical`, C(η) = (1 − η)I + η·K_emp,
    q_c(η) = η·q_c, measured on UVH-26 (`uvh26_kernel.md`, decision record with the values);
    area noise and bias keep the synthetic schedule, so the two curves differ only in (C, q).
    Detector: RT-DETRv2-X (decision 0017).
  - *real-calibrated, second detector* (secondary arm, decision 0019):
    `sensing.kernel: empirical_yolov11x`, the same construction with YOLOv11-X's measured
    kernel. Its misclassification is close to RT-DETR's, its miss rate is 20–36 % against
    4–7 %, so the two measured arms bracket the synthetic grid (η about 0.1–0.2 and 0.6–1.0).
    The confidence threshold 0.5 is part of both conditions.
  - η = 0 is the same condition under every kernel and is run once: 16 conditions.
- **Methods:** HAPLight-RL (CAS, E1 checkpoints at E1's operating point, every training
  seed); GreedyHAP; GreedyHAP-SA; MaxPressure; CABP; FixedTime (Webster on peak flows,
  senses nothing, so its curve is flat by construction and serves as the reference line);
  learned baselines that passed G02, as secondary comparators. No retraining: E3 evaluates.
- **Test seeds:** 3000–3019 (`evaluation.robustness_episodes_per_seed` = 20; used by no other
  experiment). The same seeds are used at every η and under both kernels, so a seed's demand
  is identical across the curve (common random numbers). The sensing RNG is spawned from the
  episode seed alone (`src/env.py`), so a seed also reuses the same sensing random stream at
  every η and under both kernels.
- **Episodes:** one fresh process per episode, `maxtasksperchild=1`, `chunksize=1`.

## Outcomes

- **Primary:** relative ATT, r_m(η) = ATT_m(η) / ATT_m(0) on the same (training seed, test
  seed), for method m (ATT over completed trips; kept as primary by the D08 pilot,
  `pilot_metric.md`, outcome A).
- **Sensitivity:** the same analysis on relative att_ins (ATT including SUMO insertion
  delay, `src/metrics.py`).
- **Secondary:** relative AQL (vehicles and weight-units), throughput; deadlock and unserved
  demand counts per (method, η, kernel) with Wilson 95 % CIs (decision 0014).

## Analysis

1. **Slope.** Per (method, scenario, kernel): OLS slope β_m of r_m(η) on η over the six grid
   points, fitted per (training seed, test seed) pair and averaged.
2. **H3 test.** Δ = β_RL − β_c for each comparator c ∈ {GreedyHAP, MaxPressure, CABP}
   (GreedyHAP-SA and the learned baselines reported with the same statistic, outside the
   family). Crossed bootstrap (`evaluation.bootstrap_resamples`): each resample draws the
   training seeds of each method and the test seeds independently with replacement; the
   test-seed draw is shared by the two methods, so the comparison stays paired on demand
   (a classical method has one "training seed"). One-sided p = (1 + #{Δ_b ≥ 0}) / (B + 1);
   H3 holds against c if its Holm-adjusted p < 0.05, Holm across the three comparators
   within each (scenario, kernel) family. The 95 % percentile interval of Δ is reported. The synthetic and RT-DETR families are primary; the YOLO
   family is secondary (reported with the same test, not part of the H3 verdict).
3. **Out of distribution.** Secondary: the same comparison restricted to r(1.0), and the
   slope on {0.6, 0.8, 1.0} only.
4. **Real-calibrated vs synthetic.** Descriptive: each method's curve under all three
   kernels on one plot; the difference of slopes between kernels with its CI. No hypothesis
   test. The small-box tercile kernels (0017) are a report-only sensitivity.
5. **Absolute level.** A slower degradation from a worse starting point is not a win on its
   own: E3 reports ATT(η) in absolute terms beside r(η), and the text states both.

## Deadlocked or stranded episodes

Settled by the D08 pilot (`pilot_metric.md`, tag `pilot-E03`, outcome A: no stranded
episode, no deadlock and an insertion gap below 0.7 % in every cell for the classical
methods under both noisy kernels at η ≤ 1.0). ATT over completed trips is finite for every
episode, including a deadlocked one, so every episode enters the slope. Per (method,
kernel, η) cell E3 reports deadlocks and unserved-demand episodes (decision 0014) with
Wilson 95 % intervals, and the vehicles still waiting to enter at the end (sum of
`unserved_end`) beside completed trips.

The pilot did not cover HAPLight-RL or the learned baselines. Rule fixed now: if any cell
has a stranded episode by the pilot's definition (`unserved_end` > 0 where the same pair at
η = 0 had 0, or TP < 0.95 × TP(η = 0)) or a deadlock, the att_ins sensitivity for that
scenario is shown beside the primary result in the main text, not only in the appendix, and
the text names the cells.

## Jobs and compute

`make_jobs.py` (reads E1's `manifest.json`) writes 38 jobs for 5 E1 training seeds. Per
scenario: FixedTime once at η = 0 (20 episodes); per kernel, one job for the four classical
methods that sense and one job per E1 training seed with HAPLight-RL, plus the G02-passed
learned baselines on training seeds 0–2 (`--learned-seeds 3`). η = 0 runs only under the
synthetic kernel; the measured kernels start at 0.2. Per scenario 16 conditions × 20 seeds:
4 classical = 1,280, RL = 1,600 (5 seeds), each learned baseline 960. Total ≈ 5,800
episodes without learned baselines, ≈ 9,600 with two; server. Analysis:
`analysis.py <root> --metric att` (primary) and `--metric att_ins` (sensitivity).

## Closed before commit

1. ~~Metric for deadlocked episodes~~: D08 pilot, outcome A (above).
2. ~~Learned baselines~~: MPLight and Com-MP (decision 0023), on E1 training seeds 0–2,
   on the scenarios E1 trained them on: MPLight on S2 and S3, Com-MP on S2 only.
3. ~~Training seeds~~: HAPLight-RL uses all 5 E1 training seeds; learned baselines use
   seeds 0–2. `make_jobs.py` wrote 38 jobs (2026-12-20).
4. ~~Kernel values and any row fallback~~: decision 0017 (RT-DETRv2-X, no fallback; values
   in `sensing.empirical`, copied by script).
5. ~~The measured detector is mild~~: decided by the author (0019): (a) keep the RT-DETR arm
   and (d) add YOLOv11-X as a secondary measured arm; the tercile kernel is report-only.
