# E4 — deadlock power study (pre-registration DRAFT)

Status: **draft**. Cells and sample size are set from the pilot (`pilot.md`, diagnostic D05)
by the rules fixed there, through a decision record; then this becomes `prereg.md`, tagged
`prereg-E04` before launch. Plan: H6 (storage-aware pressure cuts the deadlock rate vs MP and
HAP at ≤ MPE nominal cost) and the stress half of H4 (CAS lowers deadlock under stress).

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
and raises power. The pilot estimates that correlation. **Proposal:** n = max(300, the
pilot-based n for power 0.8), with the calculation shown in the decision record. Script:
`experiments/E04_deadlock_power/power.py --pilot <D05 episodes.csv>` (tests
`tests/test_e04_power.py`).

## Design (proposed)

- Scenarios S1, S2, S3, protected nets, eta 0.6 ⟨and eta 0: open item⟩.
- Cells: v/c 0.95, 1.05 and a surge (plan), plus at most one "high stress" cell per scenario
  chosen by pilot rule 2.
- Methods (paired on seed): FixedTime (peak, co-primary), MaxPressure, GreedyHAP,
  GreedyHAP-SA (storage-aware, the H6 method), CABP (finite-storage baseline), HAPLight-RL
  (CAS at E5's operating point) ⟨and HAPLight-RL unconstrained, needed for H4's
  "CAS lowers deadlock": open item, a 7th method⟩.
- Seeds from 9000 (used by no other experiment).
- Outcome per episode: deadlock (decision 0014), unserved demand reported separately,
  ATT/AQL for the cost side, the storage barrier's activation rate.

## Tests (proposed)

- H6, per cell: GreedyHAP-SA vs MaxPressure and vs GreedyHAP, one-sided exact McNemar on
  paired deadlock events; Holm across all H6 comparisons of the study; Wilson 95 % CIs for
  every rate; the paired risk difference with a Newcombe interval.
- H6 cost side: nominal ATT of GreedyHAP-SA vs GreedyHAP, TOST non-inferiority with margin =
  MPE, on E1's nominal runs (no new episodes).
- H4 (stress half): HAPLight-RL (CAS) vs the unconstrained policy, same test.
- A cell where no method deadlocks reports "no deadlock observed in n episodes" with the
  Wilson upper bound; it is not a failed test.

## Open items

1. Cells and n from the pilot (decision record).
2. eta 0.6 only, or both eta.
3. Whether the unconstrained policy joins as a 7th method (needed for H4's stress claim).
4. theta: kept at `hap.storage_aware_theta` unless the pilot's activation rates call for a
   change, which then goes through a decision record before the tag.
