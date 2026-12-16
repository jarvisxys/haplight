# E3 — Sensing robustness (H3): pre-registration DRAFT

Status: **draft**, not tagged. Becomes `prereg.md` (tag `prereg-E03`) after E1's checkpoints
exist, the UVH-26 kernel decision record is written, and the open items below are closed.
Plan reference: H3, E3, C5. Fixed-time control is a co-primary reference in every table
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
  seed), for method m.
- **Secondary:** relative AQL (vehicles and weight-units), throughput; deadlock and unserved
  demand counts per (method, η, kernel) with Wilson 95 % CIs (decision 0014).

## Analysis

1. **Slope.** Per (method, scenario, kernel): OLS slope β_m of r_m(η) on η over the six grid
   points, fitted per (training seed, test seed) pair and averaged.
2. **H3 test.** Δ = β_RL − β_c for each comparator c ∈ {GreedyHAP, MaxPressure, CABP}
   (GreedyHAP-SA reported, outside the family). One-sided: H3 holds against c if the upper
   bound of the 95 % hierarchical bootstrap CI of Δ (training seeds, then test seeds within;
   `evaluation.bootstrap_resamples`) is below 0. Holm across the three comparators within each
   (scenario, kernel) family. The synthetic and RT-DETR families are primary; the YOLO
   family is secondary (reported with the same test, not part of the H3 verdict).
3. **Out of distribution.** Secondary: the same comparison restricted to r(1.0), and the
   slope on {0.6, 0.8, 1.0} only.
4. **Real-calibrated vs synthetic.** Descriptive: each method's curve under all three
   kernels on one plot; the difference of slopes between kernels with its CI. No hypothesis
   test. The small-box tercile kernels (0017) are a report-only sensitivity.
5. **Absolute level.** A slower degradation from a worse starting point is not a win on its
   own: E3 reports ATT(η) in absolute terms beside r(η), and the text states both.

## Deadlocked episodes

A deadlocked episode has no finite ATT. ⟨Open item; proposal:⟩ the primary curve uses ATT
including insertion delay (finite for every episode, and it charges unserved demand), with
the plain-ATT curve on non-deadlocked pairs as sensitivity; deadlock counts are reported per
cell beside the curve. E1 uses worst-rank for its rank tests, which has no analogue for a
slope.

## Compute

S2 + S3 × 16 conditions × 20 seeds × (5 classical + RL × 3–5 training seeds + passed learned
baselines) ≈ 5,100–7,300 episodes; server.

## Open items

1. Metric for deadlocked episodes (above).
2. Which G02-passed learned baselines enter (follows G02's outcome).
3. Training seeds 5 vs 3 (follows E1).
4. ~~Kernel values and any row fallback~~: decision 0017 (RT-DETRv2-X, no fallback; values
   in `sensing.empirical`, copied by script).
5. ~~The measured detector is mild~~: decided by the author (0019): (a) keep the RT-DETR arm
   and (d) add YOLOv11-X as a secondary measured arm; the tercile kernel is report-only.
