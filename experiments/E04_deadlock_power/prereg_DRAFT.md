# E4 — deadlock power study (pre-registration DRAFT)

Status: **draft**. Cells and sample size are set from the pilot (`pilot.md`, diagnostic D05)
by the rules fixed there, through a decision record; then this becomes `prereg.md`, tagged
`prereg-E04` before launch. Plan: H6 (storage-aware pressure cuts the deadlock rate vs MP and
HAP at ≤ MPE nominal cost) and the stress half of H4 (CAS lowers deadlock under stress).

**After D05/D06 (decisions 0016, 0018, 0019).** No method deadlocked in 810 pilot episodes,
and no pilot rule added a cell. The author chose the framing (0019): the safety claim rests
on the certified guarantee; E4 reports "no deadlock observed" with Wilson upper bounds, and
H6 / the stress half of H4 are reported as not testable as deadlock-rate comparisons on these
nets. A graded **spillback share** (definition in 0019) is a pre-registered secondary
outcome, reported per cell and method without a hypothesis test (D07 smoke: it is zero in
nearly every episode, 0019). The McNemar power section below stays as the record of
why n was proposed; with no deadlocks expected, n is set for the upper bound and the
spillback comparison (open item 1).

## Power: correction to the plan

The plan says n = 200 paired episodes per cell is "powered for 5 % vs 1 %". For McNemar's
test with deadlock events independent within a pair, it is not:

| pairs per cell | power, 5 % vs 1 %, α = 0.05 (exact McNemar, 4,000 simulations) |
|---|---|
| 200 | 0.58 |
| 300 | 0.80 |
| 400 | 0.91 |

(Connor's approximation gives n = 287.) Positive correlation within a pair (both methods
deadlock on the same hard seed) leaves fewer discordant pairs at the same rate difference
and raises power. The pilot estimates that correlation. (Superseded: the pilots found no
deadlock in 810 episodes (0016, 0018), so deadlock rates are not compared (framing A, 0019)
and n is set by the Wilson bound instead: n = 100, decision 0021.) Script:
`experiments/E04_deadlock_power/power.py --pilot <D05 episodes.csv>` (tests
`tests/test_e04_power.py`).

## Design (proposed)

- Scenarios S1, S2, S3, protected nets, eta 0.6 (0021 item 8).
- Cells: v/c 0.95, 1.05 and the surge cell v/c 1.05 + the 15-min surge (`vc1.05+surge`;
  the config's surge test level `demand.scale_surge` is v/c ≈ 1.05). The pilots added no
  "high stress" cell (0016, 0018). 9 cells, n = 100 (seeds 9000-9099), 7 methods: 6,300
  episodes.
- Runner: `scripts/deadlock_pilot.py` (the pilots' episode code) with `--eta 0.6`, the E1
  CAS overlay, and the learned drivers `HAPLight-RL` / `HAPLight-RL-unconstrained`, which
  load E1's checkpoints (seed k uses checkpoint k mod 5 for the CAS policy, k mod 3 for the
  unconstrained one). One run per scenario: `make_jobs.py` -> `jobs.tsv`. Analysis:
  `analysis.py <E4 root> --e1 <E1 root>` (`tests/test_e04_analysis.py`).
- Smoke (2026-12-17, laptop, `D:\haplight-data\runs\E04_smoke`): S3, `vc0.95` and
  `vc1.05+surge`, 2 seeds, GreedyHAP-SA and both learned drivers with the 1-iteration E1
  smoke checkpoints: all 12 episodes ran, no deadlock. The untrained unconstrained policy
  already engaged the storage barrier in 17-21 % of decisions, against about 1 % for the CAS
  policy and GreedyHAP-SA.
- Methods (paired on seed): FixedTime (peak, co-primary), MaxPressure, GreedyHAP,
  GreedyHAP-SA (storage-aware, the H6 method), CABP (finite-storage baseline), HAPLight-RL
  (CAS at E5's operating point), and HAPLight-RL unconstrained (7th method, 0021 item 6:
  trained with E1, seeds 0-2, `--action-set none`; reported descriptively).
- Seeds from 9000 (used by no other experiment).
- Outcome per episode: deadlock (decision 0014), unserved demand reported separately,
  ATT/AQL for the cost side, the storage barrier's activation rate, and the spillback share
  (`HAPLightEnv(measure_spillback=True)`, decision 0019).

## Tests (proposed)

- H6, per cell: GreedyHAP-SA vs MaxPressure and vs GreedyHAP, one-sided exact McNemar on
  paired deadlock events; Holm across all H6 comparisons of the study; Wilson 95 % CIs for
  every rate; the paired risk difference with a Newcombe interval.
- H6 cost side: nominal ATT of GreedyHAP-SA vs GreedyHAP, TOST non-inferiority with margin =
  MPE, on E1's nominal runs (no new episodes).
- H4 (stress half): HAPLight-RL (CAS) vs the unconstrained policy, same test.
- A cell where no method deadlocks reports "no deadlock observed in n episodes" with the
  Wilson upper bound; it is not a failed test.
- Spillback (secondary, descriptive, 0019): per cell and method, the mean spillback share;
  for GreedyHAP-SA vs MaxPressure and vs GreedyHAP, and HAPLight-RL (CAS) vs the
  unconstrained policy if it joins, the paired mean difference with a 95 % bootstrap
  interval. No hypothesis test.

## Open items

1. ~~n~~: 100 episodes per cell and method (0021 item 7; Wilson 3.7 % per cell, 0.43 %
   pooled over 9 cells). ~~Cells~~: plan cells only (0016, 0018).
2. ~~eta~~: 0.6 only (0021 item 8).
3. ~~7th method~~: the unconstrained policy joins (0021 item 6).
4. theta: kept at `hap.storage_aware_theta` unless the pilot's activation rates call for a
   change, which then goes through a decision record before the tag.
5. ~~Spillback test~~: descriptive only (0019, confirmed in 0021 item 9).
