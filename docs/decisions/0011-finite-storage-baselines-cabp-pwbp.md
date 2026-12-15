# 0011 — Finite-storage MP baseline: CABP implemented; PWBP deferred; Com-MP licence

Date: 2026-12-15. Status: CABP in `src/controllers.py`, tests in `tests/test_cabp.py`.
Review point for the author: the plan's row reads "CABP, PWBP or Hao et al."; only CABP
is planned for the tables unless time allows PWBP (see below).

## CABP

Source, read directly: Gregoire, Qian, Frazzoli, de La Fortelle and Wongpiromsarn,
"Capacity-aware backpressure traffic signal control", IEEE TCNS 2015, arXiv:1309.6484v3.

As published (Algorithm 1, Eq. 5):

- Road pressure Π_a = P(Q_a), where
  P(Q) = min(1, [Q/C∞ + (2 − C/C∞)(Q/C)^m] / [1 + (Q/C)^(m−1)]).
- Link weight W_ab = d_ab · max(Π_a − Π_b, 0).
- Phase = argmax_p Σ W_ab μ_ab(p).
- The constants m = 2, C∞ = 200 and the lane capacity rule (length / 7.5 m) are the paper's
  own experimental values (Sec. V-A). They are in `configs/default.yaml` under
  `baselines.cabp`.

Choices made here, all applied to CABP's inputs only:

1. **Q_a is the whole incoming road, each vehicle once.** Summing `counts_hat` over movements
   counts shared-lane vehicles twice (decision 0007). The env therefore has an opt-in channel,
   `in_edge_counts=True`, giving `info["in_edge_counts_hat"]`: halting vehicles within the
   catchment on each incoming edge, through the same sensing model (dropout, class confusion,
   per-edge bias).
2. **The channel has its own seed stream.** It is the fourth child of the episode
   SeedSequence; `spawn(4)[:3] == spawn(3)`, so the SUMO, sensing and env streams are
   unchanged. `test_in_edge_channel_leaves_other_channels_identical` checks that every
   existing channel is bit-identical with the flag on and off (S1, S2, η = 0.6).
3. **Q_b** is `counts_hat_downstream`, the same downstream channel MaxPressure reads.
4. **Counts are raw vehicles (ρ = 1)**, as in the paper. A two-wheeler counts as one vehicle
   against a 7.5 m slot, so mixed queues reach P = 1 earlier than their physical
   occupancy. This is the published method; HAP's area weighting is what it lacks.
5. **Capacity uses the visible lane length**: Σ over the edge's lanes of
   min(lane length, catchment_length_m) / 7.5. The counts stop at the catchment, so a
   whole-edge capacity could never be reached. This is the same reason the HAP storage
   reference is the visible part (decision 0005).
6. **d_ab = 1** for every movement that exists; **μ_ab = env.mu**, the service rates every
   other pressure controller uses.
7. **Ties follow Theorem 2.** Prefer phases containing a movement with waiting vehicles,
   Q_b < C_b and μ > 0. Among those, keep the current phase if it qualifies, otherwise take
   the lowest index.
8. **Cadence.** The paper's 15 s slot (including 4 s yellow) is replaced by this study's
   decision interval and g_min mask, as for every other controller.

The road pressure is tested against Eq. (5), including a hand-computed value and
P(0) = 0, P(C) = 1 and monotonicity. The controller's choice is tested against an
independent re-computation of Algorithm 1 on S2.

## PWBP: deferred

Source: Li and Jabari, "Position weighted backpressure intersection control for urban
networks", TR-B 128 (2019) 435–461, doi 10.1016/j.trb.2019.08.005, arXiv:1810.11406 (v4).
The arXiv ID 1708.06359 noted earlier was wrong.

What a faithful PWBP needs (Eqs. 7, 22, 30, 60, 61):

- densities along the whole link, per destination arc, weighted linearly by position: x/l_a
  upstream and (l_b − x)/l_b downstream;
- turning splits π on the downstream arc;
- an expected flux built from empirically estimated demand and supply distributions;
- random tie-breaks among maximisers.

The paper gives no numeric parameters (c_ab, τ_n, saturation flow, link lengths), and in
its network experiments it does not say how the densities were measured.

An implementation here would need a new per-vehicle position channel with destinations, and
a choice of flux model, so most of it would be our adaptation rather than the published
method. The plan accepts CABP alone for this row ("CABP, PWBP or Hao et al."). PWBP is
added only if time remains after Com-MP and the RESCO fidelity gates. It is cited in
related work either way.

## Com-MP: reimplement, do not copy

github.com/bryan-zjc/Com-MP (checked 2026-12-15, last push 2026-11-23) has no licence file,
so its code is all rights reserved and is not copied into this public repository. The
adaptation is written from the paper (arXiv:2610.31037), and the repository is used only to
confirm details. Mechanism to reimplement:

- A shared MAPPO actor picks α ∈ {0, .25, .5, .75, 1} per intersection.
- The phase is the argmax of (1 − α)·minmax(P_1) + α·minmax(P_2) over phases. Ties go to
  the current phase. A non-positive raw mix falls back to round-robin.
- The critic sees the mean and max of all observations.
- The reward is the queue reduction minus 0.1 × the queue level (halting vehicles on the
  incoming links).

Here P_1 is count-MP and P_2 is HAP, as the plan specifies.

### Com-MP implementation notes (same day)

- **Pressures are clamped.** The constituents score a movement as μ·max(diff, 0), as in the
  authors' code. Each phase score is therefore ≥ 0, and the round-robin fallback fires only
  when no movement has positive pressure. The first version did not clamp. The fallback then
  fired whenever every phase was ≤ 0, and untrained Com-MP was 39 s slower than MaxPressure
  on a one-seed smoke run. Because of the clamp, α = 0 and α = 1 equal count-MP and HAP with
  clamped weights, not exactly the unclamped MaxPressure and GreedyHAP controllers. The test
  checks both extremes against an independent recomputation on S1, S2 and S3.
- **MP and HAP rarely disagree on S2.** Over 1800 s (seed 0, η = 0.3), α changed the executed
  phase in 38 of about 1,956 free decisions (about 2 %); the remaining decisions carry no
  actor gradient. The learned mix has little room on S2, so expect Com-MP to sit close to
  clamped MP/HAP. On S3, 3 % of decisions were actor-valid in the smoke run.
- **Possible confound for the author.** In a one-seed S1 smoke run (η = 0.6, seed 101,
  untrained Com-MP), ATT was:
  - MaxPressure 233.0 s and GreedyHAP 232.5 s;
  - clamped Com-MP 219.8 s;
  - CABP 218.1 s, which also clamps (max(Π_a − Π_b, 0));
  - FixedTime 208.5 s.

  If this holds over more seeds, clamping negative weights accounts for part of any gain
  over plain MP and HAP. A clamped GreedyHAP ablation would then belong in E1/E3. This is a
  smoke observation, not a result.
- `scripts/train_com_mp.py` has no in-process sequential mode: every episode runs in a fresh
  process through `train.py`'s watchdog pool.
