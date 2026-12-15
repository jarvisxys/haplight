# E4 pilot (diagnostic D05): where do deadlocks occur on the protected nets?

Status: committed before launch. Design aid for E4 only; tests no hypothesis.

## Why

The plan's E4 (H6) compares deadlock rates at v/c 0.95 / 1.05 and a 15-min surge, with
200 paired episodes per cell, "powered for 5 % vs 1 %". Decision 0013 found no gridlock
for MaxPressure or GreedyHAP at a stationary v/c 1.05 on the protected nets (0 of 5 each),
and a storage barrier that never engages for them. FixedTime's "gridlock" on S1 was an
insertion backlog (decision 0014 now reports that as unserved demand, separate from
deadlock). If no method deadlocks in the plan's cells, H6 cannot be tested there, and
E4's cells need to be chosen with data, by a rule fixed now.

## Design

- Script: `scripts/deadlock_pilot.py` (one SUMO episode per spawned process,
  `maxtasksperchild=1`, `chunksize=1`). Revision and config hash in `manifest.json`.
- Scenarios S1 (arterial5), S2 (grid4x4), S3 (omr4); current protected nets and
  `configs/default.yaml` (decisions 0012-0014); eta = 0; area estimator.
- Conditions (demand scale = scale_nominal x level / 0.85, built by `scripts/build_nets.py`):
  `vc0.95`, `vc1.05`, `vc1.20`, `vc1.35`, `vc0.85+surge`, `vc1.05+surge`
  (surge = `demand.surge`: x2.0 from 1800 s for 900 s).
- Methods: FixedTime (Webster on peak flows, 0014), MaxPressure, GreedyHAP,
  GreedyHAP-SA (storage-aware, theta = `hap.storage_aware_theta`), CABP.
- Seeds 7000-7005 (6 per cell, 540 episodes). **Pilot episodes are never pooled with E4's
  confirmatory episodes or used in any confirmatory test** (seed range: amendment below).
- Recorded per episode: deadlock and unserved demand (0014 definitions,
  window `evaluation.deadlock_window_s`), in-network count at the end, last arrival,
  largest gap between arrivals, ATT, AQL (weighted and vehicles), throughput, the old
  `gridlock` flag, and a shadow storage-barrier measurement whatever method drives:
  the share of intersection-decisions where the barrier cuts any mu for
  theta in {0.05, 0.10, 0.15, 0.20, 0.30}, and the share where storage-aware greedy
  would pick a different phase from plain greedy at the configured theta.

## How the pilot shapes E4 (fixed before the data)

1. E4 keeps the plan's cells (v/c 0.95, 1.05, surge) for every method, as pre-registered
   stress conditions, whatever the pilot shows.
2. If no method deadlocks in any pilot episode of those cells, E4 adds one "high stress"
   cell per scenario: the lowest ladder level (vc1.20, then vc1.35, then vc1.05+surge)
   at which at least one of MaxPressure, GreedyHAP or FixedTime deadlocked in at least
   1 of its 6 pilot episodes. A scenario with no such level gets no extra cell, and E4
   reports "no deadlock observed" for it with Wilson bounds.
3. The pilot's rates set E4's sample size only through a stated power calculation in
   E4's prereg (McNemar, alpha 0.05, power 0.8); the plan's n = 200 is the floor.
4. Theta: the activation rates under stress are reported (the author's E0 request).
   Any change to theta goes through a decision record and is fixed before E4 launches.
5. The outcome is written up as a decision record before E4's prereg is committed.

## Amendment (2026-12-15, minutes after launch, no results seen)

The note above first said E4's confirmatory seeds start at 8000; E2 already used 8000-8019.
E4's confirmatory seeds will be 9000 onwards (used by no other experiment). The pilot's
seeds 7000-7005 overlap G01's 7000-7004, but G01 ran on the nominal nets and the pilot on
stress-level route files, so no episode is shared; the pilot continues unchanged.
