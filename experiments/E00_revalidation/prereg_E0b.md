# E0b — second E0 pass on the decision-0005 constants (pre-registration amendment)

Written and committed 2026-12-15 before launch; tag `prereg-E00b`. The author approved
decision 0005 and this pass. Decision 0005 changed μ (per_metre_width 0.55 → 0.2533), the
global ā (7.686 → 8.153) and the storage reference (edge → visible). μ drives GreedyHAP, which
drove the E0 capacity sweep, the ā_m counts, B and the occupancy episodes, so those are
repeated on the new constants. C1/C2 measure neither μ nor ā and are not repeated.

## Runs (college server, same commands, seeds and scripts as `prereg.md`, new revision)

E0-K (s1, s2), E0-A, E0-B, E0-S, plus D01 re-measured (`scripts/cas_set_size.py`, greedy driver,
seeds 5000–5009, η ∈ {0, 0.6}). D01 records the new median positive P*, so the E5 grid's C values
can be read relative to the pressure scale. The grid itself is fixed (decision 0004).

## Rules

Same as `prereg.md`: R1 for capacity (current = config), R2 for the ā_m files (current = the
installed files), R4 for B, R5/R6 for occupancy. The analysis is `analysis.py` with C1/C2
skipped when `c1c2/` is absent. Results go to decision record 0006, which is applied without a
further author review. This was delegated by the author on 2026-12-15: "go with the best
decisions, ask only if important". If R1 replaces a capacity, the scenario's nets are rebuilt
with `scripts/build_nets.py` at the new scale_nominal before E5.
