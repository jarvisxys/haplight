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
- **Sensing conditions:** two kernels × η ∈ `sensing.eval_eta_grid` {0, 0.2, 0.4, 0.6, 0.8, 1.0}.
  - *synthetic*: the default model (misclassification θmax·η, dropout q_max·η, area noise,
    per-movement catchment bias).
  - *real-calibrated*: `sensing.kernel: empirical`, C(η) = (1 − η)I + η·K_emp,
    q_c(η) = η·q_c, measured on UVH-26 (`uvh26_kernel.md`, decision record with the values);
    area noise and bias keep the synthetic schedule, so the two curves differ only in (C, q).
  - η = 0 is the same condition under both kernels and is run once: 11 conditions.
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
   (scenario, kernel) family.
3. **Out of distribution.** Secondary: the same comparison restricted to r(1.0), and the
   slope on {0.6, 0.8, 1.0} only.
4. **Real-calibrated vs synthetic.** Descriptive: each method's curve under both kernels on
   one plot; the difference of slopes between kernels with its CI. No hypothesis test.
5. **Absolute level.** A slower degradation from a worse starting point is not a win on its
   own: E3 reports ATT(η) in absolute terms beside r(η), and the text states both.

## Deadlocked episodes

A deadlocked episode has no finite ATT. ⟨Open item; proposal:⟩ the primary curve uses ATT
including insertion delay (finite for every episode, and it charges unserved demand), with
the plain-ATT curve on non-deadlocked pairs as sensitivity; deadlock counts are reported per
cell beside the curve. E1 uses worst-rank for its rank tests, which has no analogue for a
slope.

## Compute

S2 + S3 × 11 conditions × 20 seeds × (5 classical + RL × 3–5 training seeds + passed learned
baselines) ≈ 3,500–5,000 episodes; server.

## Open items

1. Metric for deadlocked episodes (above).
2. Which G02-passed learned baselines enter (follows G02's outcome).
3. Training seeds 5 vs 3 (follows E1).
4. ~~Kernel values and any row fallback~~: decision 0017 (RT-DETRv2-X, no fallback; values
   in `sensing.empirical`, copied by script).
5. New, from 0017: the measured detector is mild. At η = 1 the empirical arm's
   misclassification is 0.1–6.4 % and its miss rate 3.7–6.9 %, about synthetic η 0.1–0.2.
   The real-calibrated curve over η ∈ [0, 1] therefore spans only "perfect" to "this
   detector" in (C, q). Its slope will mostly reflect the area noise and bias, which keep
   the synthetic schedule. Options for the author:
   - (a) keep the design and report it as "measured detector error costs little";
   - (b) also run a stressed empirical arm (for example C = (1 − η)I + η·K_emp^k, or the
     small-box tercile kernel) and pre-register it as secondary;
   - (c) drop the empirical arm to one point (η = 1) beside the synthetic curve.
   - (d) added after the YOLO run (0017): use the YOLOv11-X kernel as a second measured
     arm. It is a real released detector, with the same misclassification as RT-DETR but
     dropout of 20-36 % (synthetic η 0.6-1.0), so the two measured arms span the grid
     without a constructed stress. Caveat: its miss rate depends strongly on the
     threshold (0.13-0.22 at conf 0.3), so the fixed conf 0.5 is part of the condition.
   Proposal (revised): (a) plus (d) as a secondary arm; the tercile kernel stays a
   report-only sensitivity.
