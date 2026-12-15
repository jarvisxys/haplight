# E4 pilot 2 (diagnostic D06): does a lane-closure incident produce deadlock?

Status: committed before launch. A design aid for E4 only; it tests no hypothesis.
Context: D05 (`pilot.md`) found no deadlock in 540 episodes on the protected nets under
demand stress (decision 0016). The plan's stress list also has a lane-closure incident,
fixed in decision 0016 (`stress.incident`, `src/stress.py`) before this pilot.

## Design

- Script: `scripts/deadlock_pilot.py`. It runs one SUMO episode per spawned process
  (`maxtasksperchild=1`, `chunksize=1`), with the same metrics and shadow storage-barrier
  measurement as D05. The revision and config hash are recorded in `manifest.json`.
- Conditions: `vc0.95+incident`, `vc1.05+incident`, `vc1.20+incident`. Each uses D05's
  route files for its level, with the incident added (a car stopped in the kerb lane of the
  busiest signal-to-signal link, 1800–2700 s).
- Scenarios S1, S2, S3; eta 0; area estimator.
- Methods: FixedTime, MaxPressure, GreedyHAP, GreedyHAP-SA, CABP.
- Seeds 7000–7005, the same as D05. Each incident episode therefore pairs with the D05
  episode that has the same demand and no incident, so the incident's own effect is visible.
  Pilot episodes are never used in a confirmatory test; E4's seeds start at 9000.
- 270 episodes. Output: `D:\haplight-data\runs\D06_incident_pilot\`.

## How the pilot shapes E4 (fixed before the data)

1. If at least one of MaxPressure, GreedyHAP or FixedTime deadlocks in at least 1 of its 6
   episodes in a scenario's incident cell, E4 adds that scenario's incident cell at the
   lowest such level (0.95, then 1.05, then 1.20). The plan's cells stay as well.
2. If no method deadlocks in any incident cell:
   - E4 runs only the plan's cells, as pre-registered stress conditions that report
     deadlock upper bounds (Wilson).
   - H6 and the stress half of H4 are reported as not testable as deadlock-rate comparisons
     on the protected nets.
   - The paper's safety framing goes back to the author with D05 and D06 (decision 0016).
3. E4's sample size, if a cell qualifies under rule 1, comes from `power.py --pilot` on this
   pilot's episodes with the D05 rule: n = max(300, the n for power 0.8).
4. Reported whatever happens:
   - per cell and method, deadlock and unserved demand;
   - the paired change in ATT and unserved demand against D05;
   - the time the incident car was actually inserted (later than 1800 s if its spot was
     occupied);
   - the storage barrier's activation rate.
5. The outcome goes in a decision record before E4's prereg.
