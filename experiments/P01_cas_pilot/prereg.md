# P01 — HAPLight-RL-CAS pilot on S1 (pre-registration)

Written and committed before launch, 2026-12-15. Plan Sec. "Immediate next steps" item 8 and
the week-3 gate "Pilot beats greedy HAP". This is a pilot: it chooses a starting operating
point and checks that CAS-constrained learning is viable. It is not a confirmatory test and
its numbers do not enter the paper's main tables.

## Design

- Scenario S1 (`nets/arterial5`), libsumo, SUMO 1.27.1, measurement pipeline after the
  2026-09-09 fix and the 2026-11-04 reset fix. All runs on the college server (one backend,
  one pipeline).
- Training: `scripts/train.py`, 40 iterations, 8 parallel episodes per iteration
  (`rl.ppo.parallel_episodes`), η ~ U[0, 0.6] per episode, training seeds 0, 1, 2, all other
  settings from `configs/default.yaml`.
- Arms (3 × 3 seeds = 9 runs):
  - `cas_c6`: `--action-set cas --override experiments/P01_cas_pilot/cas_c6.yaml` (γ = 0, C = 6)
  - `cas_c25`: `--action-set cas --override experiments/P01_cas_pilot/cas_c25.yaml` (γ = 0, C = 25)
  - `none`: `--action-set none` (g_min mask only, unconstrained)
  C values from decision record 0001 (≈ 0.25× and 1× the S1 median positive P* on validation
  seeds 5000–5009).
- Evaluation: final checkpoint (iteration 39) of every run with `scripts/evaluate_policy.py`,
  the matching `--action-set`/`--override`, validation seeds 100–119 (n = 20; disjoint from the
  evaluation seeds 0–9 and from D01's 5000–5009), η ∈ {0, 0.6}, controllers FixedTime,
  MaxPressure, GreedyHAP, GreedyHAP-SA (CAS arms) and HAPLight-RL. Paired on (seed, η).

## Outcomes

- Primary: ATT, paired difference HAPLight-RL vs GreedyHAP at η = 0.6 (positive = RL better).
  Per training seed: median over the 20 validation seeds. Pooled: median over the 60 pairs, with
  a BCa 95 % CI (descriptive; the pilot does not use a hierarchical bootstrap).
- Secondary: AQL and throughput (same pairing), gridlock count (Wilson CI), and from training
  logs the CAS single-phase rate and the η = 0 return trend.

## Decision rules (fixed now)

1. **Operating point.** Among `cas_c6` and `cas_c25`, choose the arm with the larger pooled
   median ATT improvement over GreedyHAP at η = 0.6, provided its gridlock count does not exceed
   GreedyHAP's. If the two arms differ by less than the MPE (2 % of GreedyHAP's median ATT),
   choose the smaller C (stronger guarantee).
2. **Gate "pilot beats greedy HAP".** Passes if the chosen arm's pooled median ATT difference vs
   GreedyHAP at η = 0.6 is > 0 AND its per-seed median difference is > 0 in at least 2 of 3
   training seeds. If it fails: no E1 launch; write a decision record with the diagnosis
   (reward, observation, iteration budget, C) before any further tuning.
3. **H4 preview (descriptive only).** Report CAS vs `none` ATT and gridlock. H4 itself is tested
   later with TOST and McNemar at the pre-registered sample sizes; nothing here is a test of H4.
4. Refutations and failed gates are reported in `docs/STATUS.md` and a decision record.

## Known limitations recorded before launch

- Storage-aware pressure equals plain HAP on S1 (decision 0001, θ never engages), so
  GreedyHAP-SA is expected to equal GreedyHAP and the CAS is effectively the plain-pressure CAS.
- 40 iterations is the plan's pilot length; v2's full runs used 100.
