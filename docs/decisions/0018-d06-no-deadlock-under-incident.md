# 0018 — D06 pilot: no deadlock under the lane-closure incident either

Date: 2026-12-16. Status: recorded (pilot rule 2 applied; no value changed; the safety
framing is open for the author). Context: `experiments/E04_deadlock_power/pilot_incident.md`
(tag `pilot-D06`), decisions 0014 and 0016. Data: `D:\haplight-data\runs\D06_incident_pilot\`
(`episodes.csv`, `manifest.json`), 270 episodes, revision and config hash in the manifest.

## Outcome

**No method deadlocked in any of the 270 episodes** (decision 0014 definition). This covers
S1, S2 and S3, the five D05 methods, at v/c 0.95, 1.05 and 1.20 with the incident, seeds
7000-7005, paired with D05. The largest gap between trip completions in any episode is 121 s,
and every episode completed at least 105 trips in its last 300 s.

Pilot rule 2 applies:
- no incident cell joins E4; E4 runs the plan's cells as stress conditions and reports
  deadlock upper bounds (Wilson);
- H6 and the stress half of H4 are not testable as deadlock-rate comparisons on the
  protected nets;
- the safety framing goes back to the author (below).

`power.py --pilot` is not run: there are no deadlocks, so there are no discordant pairs.

Wilson 95 % upper bounds on the per-episode deadlock rate, D05 and D06 pooled (0 events):
per method and scenario 0 of 54 gives 6.64 %; per method 0 of 162 gives 2.32 %; all methods
0 of 810 gives 0.47 %. These are bounds for these nets, demand levels and incident, not for
signalised networks in general.

## Effect of the incident

Small. The mean paired change in ATT against D05 (same seed, method, scenario, level) is
between −1.1 % and +2.4 % in every scenario and level; single episodes range from −13.6 %
to +17.5 %. Unserved demand changes in at most one of six episodes per cell. The busiest
signal-to-signal link loses its kerb lane for 900 s, and vehicles change lanes around the
car, so on these nets the incident is mild.

## Insertion delay on S3 (a design limitation)

The incident car is inserted at 1800 s only if its spot is free; otherwise it is inserted at
the first step that it is (pilot note, rule 4).

| scenario | inserted after 1810 s | median delay | largest delay | still present at 3600 s |
|---|---|---|---|---|
| S1 | 2 % | 1 s | 225 s | 0 |
| S2 | 8 % | 1 s | 309 s | 0 |
| S3 | 63 % | 89 s | 1,729 s | 24 of 90 |

On S3 the kerb lane of `n3_n2` is usually queued past the 100 m point at 1800 s, so the
blockage starts late, and its timing depends on the controller (median insertion: CABP
2,427 s, the others 1,836-1,889 s). On S3 the incident exposure is therefore not equal
across methods, and an S3 incident comparison between methods would be confounded. This does
not change the outcome (no deadlock in any episode, whatever the exposure).

If the incident stress is reused in a confirmatory experiment, it should block the lane
deterministically at `start_s`, for example by closing it (`lane.setDisallowed`) or by
stopping the vehicle already at that spot, instead of inserting a new car. That change needs
its own test and a note before launch; it is not made here.

## Storage barrier

Activation at θ = 0.15 is as in D05: GreedyHAP ≤ 0.6 % of decisions per episode, CABP ≤ 3.9 %,
MaxPressure ≤ 10.8 %, FixedTime ≤ 14.0 %. GreedyHAP-SA and GreedyHAP disagree in at most 0.07 %
of decisions. θ stays 0.15.

## Consequence for the paper (for the author)

Taken together, D05 and D06 (810 episodes, demand up to v/c 1.35, two surges, a lane
closure) found no deadlock for any method, including MaxPressure and FixedTime, which have
no storage awareness. Stress shows up as an insertion backlog at the network's edges. The
"safety (gridlock)" pillar cannot be shown as a deadlock-rate difference on these nets. The
options are listed in STATUS.md for the author; this record only fixes the facts.
