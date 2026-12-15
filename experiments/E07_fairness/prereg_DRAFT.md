# E7 — Fairness across vehicle classes: pre-registration DRAFT

Status: **draft**, not tagged. Becomes `prereg.md` (tag `prereg-E07`) before E1's analysis is
run. Plan reference: E7 ("per-class AWT, Gini, PWD; 2W penalty check"). E7 runs no new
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
FixedTime-mean included). Per episode, from `metrics.compute`: `awt_<class>` and
`n_trips_<class>` for twowheeler, auto, car, bus, truck; `gini_overall`, `gini_<class>`;
`pwd` (passenger-weighted delay, `fleet.occupancy`); AWT overall. Deadlocked episodes are
excluded from E7's ratios and counted per cell (their completed trips are a biased subset).

## Primary analysis (the 2W penalty check)

- **Penalty ratio** for method m against comparator c on the same (training seed, test seed):
  R_m,c = AWT_2W(m) / AWT_2W(c). Comparators: MaxPressure (count-based) and FixedTime.
  Methods: HAPLight-RL (CAS), GreedyHAP, GreedyHAP-SA.
- **Relative penalty:** the 2W ratio against the all-vehicle ratio,
  P_m,c = R_m,c / (AWT(m) / AWT(c)). P > 1 means two-wheelers lose more (or gain less) than the
  average vehicle when m replaces c.
- **Decision rule (pre-registered):** a 2W penalty is declared for (m, c, scenario, η) when the
  95 % hierarchical BCa interval of the median P_m,c lies entirely above 1 + `mpe_att_relative`
  (2 %). "No penalty" is declared only when the interval lies entirely below 1.02; otherwise the
  result is inconclusive and reported as such. Holm across the 3 methods × 2 comparators within
  each (scenario, η) family.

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

## Open items

1. Whether the HCM-weight variant (E6) enters E7 as a comparator (it would separate "space
   weighting" from "HCM equivalents").
2. Inclusion of auto-rickshaws in the penalty check (also small and numerous).
