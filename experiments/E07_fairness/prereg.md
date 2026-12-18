# E7 — Fairness across vehicle classes: pre-registration

Status: **registered** 2026-12-19, tag `prereg-E07`, before any E1 run. The end-to-end check
that `scripts/evaluate_policy.py` writes every field below passed on 2026-12-19 (2 smoke
seeds, no NaN). Plan reference: E7 ("per-class AWT, Gini, PWD; 2W penalty check"). E7 runs no new
episodes: it analyses E1's evaluation episodes, so it must be registered before E1's results
are looked at.

## Question

HAP weights queues by space equivalents (`fleet.weight_scheme`, currently Indo-HCM:
`fleet.classes[].rho_hcm`, under which a two-wheeler counts for less than a car and a bus for
several cars). Does that weighting make the controller **penalise two-wheeler-heavy
approaches**, which carry many people per unit of road, compared with count-based max-pressure
and fixed-time control? And does it shift waiting time towards or away from passengers (buses)?

## Data

E1's test episodes (S1–S3, η ∈ {0, 0.6}, seeds 2000–2029; every method E1 runs, FixedTime and
FixedTime-mean included). Per episode, from `metrics.compute`, stored by
`scripts/evaluate_policy.py` (`extra_keys`, added 2026-12-18 before any E1 run): `awt_<class>`
and `n_trips_<class>` for twowheeler, auto, car, bus, truck; `gini_overall`, `gini_<class>`;
`pwd` (passenger-weighted delay, `fleet.occupancy`); AWT overall. A pair is excluded from E7's
ratios when either episode failed under E1's rule (deadlock, or stranded demand: throughput
below 95 % of MaxPressure's on the same seed; decision 0021), because the completed trips of a
failed episode are a biased subset; exclusions are counted per cell.

## Primary analysis (the 2W penalty check)

- **Penalty ratio** for method m against comparator c on the same (training seed, test seed):
  R_m,c = AWT_2W(m) / AWT_2W(c). Comparators: MaxPressure (count-based) and FixedTime.
  Methods: HAPLight-RL (CAS), GreedyHAP, GreedyHAP-SA.
- **Relative penalty:** the 2W ratio against the all-vehicle ratio,
  P_m,c = R_m,c / (AWT(m) / AWT(c)). P > 1 means two-wheelers lose more (or gain less) than the
  average vehicle when m replaces c.
- **Decision rule (pre-registered):** a 2W penalty is declared for (m, c, scenario, η) when the
  hierarchical BCa interval of the median P_m,c lies entirely above 1 + `mpe_att_relative`
  (2 %). "No penalty" is declared only when the interval lies entirely below 1.02; otherwise the
  result is inconclusive and reported as such. Multiplicity: the interval is computed at the
  Bonferroni level 1 − α/6 for the 3 methods × 2 comparators within each (scenario, η) family
  (an interval rule has no Holm step-down; Bonferroni is the matching correction).
- **Bootstrap:** E1's hierarchical BCa (`experiments/E01_main_comparison/analysis.py`,
  `bca_median`): training seeds, then test seeds within. Classical methods have no training
  seed and give identical episodes in every E1 evaluation file, so a classical-vs-classical
  comparison uses one file (one group, percentile interval).

## Secondary (descriptive)

- Per-class AWT table (method × class) per scenario at η = 0.6, FixedTime columns included.
- Gini of waiting time, overall and per class; PWD. Paired differences against MaxPressure and
  FixedTime with BCa intervals, no hypothesis test.
- Bus passengers: PWD and AWT_bus ratios as above (the space weight favours buses, so the
  opposite direction is the one to check).

## Interpretation fixed in advance

- A 2W penalty is a reportable cost of space weighting, stated in the abstract-level summary
  if found in the primary cell (η = 0.6) of any scenario; it is not argued away.
- PWD is the person-level equity measure; if PWD improves while a 2W penalty is found, both
  are reported side by side.

## Settled items (2026-12-18, delegated by the author)

1. ~~E6's weight variant as an E7 comparator~~: no. E6 is not designed yet and E7 must be
   registered before E1's results are seen. E6's own analysis reports the same per-class
   quantities for its variants, descriptively.
2. ~~Auto-rickshaws~~: secondary. The same statistic P with AWT_auto is reported for every
   (m, c) pair, without a verdict; the primary check stays on two-wheelers as the plan states.

## Implementation

`experiments/E07_fairness/analysis.py <E1 run root>` (tests `tests/test_e07_analysis.py`):
`e07_primary.csv` (P, interval, verdict), `e07_secondary.csv` (autos), `e07_descriptive.csv`
(bus and PWD ratios, Gini and PWD differences, 95 % BCa), `e07_levels.csv` (per-class median
AWT, FixedTime included).
