# 0014 — FixedTime on peak-period flows; unserved demand separated from deadlock

Date: 2026-12-15. Status: **author decision** ("yes go with the recommended decision", on
the two open items of decision 0013). Applied.

## 1. FixedTime is designed on peak-period flows

Finding (0013): FixedTime's Webster plan used each movement's hourly mean flow, while the
two-peak profile runs at up to 1.44 × the mean for two 10-minute periods. Practice designs a
fixed plan on peak-period flows.

Decision:
- `fixed_time.design_flow: peak` (config). Webster uses each movement's peak-period flow,
  `vph_peak` in `nets/<net>/movement_demand.json` (written by `build_nets.py`: the regular
  profile's peak, `max(_PEAK_MULTIPLIERS)` × base × scale × OD weight; a surge is not part
  of it, since a fixed plan cannot anticipate one).
- The mean-flow plan stays as a secondary column, `FixedTime-mean`
  (`evaluate_policy.py --add-controller FixedTime-mean`).
- FixedTime remains a co-primary baseline (decision 0004); "FixedTime" in every table and
  pre-registration from now on means the peak design.

S1/S2/S3 nets rebuilt; only `movement_demand.json` changed (added `vph_peak`).

Check (count estimator, η = 0, seeds 6000–6002, nominal demand; ATT s / AQL):

| net | peak design | mean design |
|---|---|---|
| S1 | 312.1 / 120.0, 324.7 / 129.8, 324.1 / 126.5 | 325.7 / 127.9, 335.1 / 135.8, 324.6 / 126.7 |
| S2 | 426.9 / 392.9, 423.0 / 408.1, 428.2 / 419.0 | 402.2 / 360.7, 409.1 / 385.3, 426.8 / 421.8 |

The peak design is better on S1 (ATT −1 to −4 %) and worse on S2 (ATT up to +6 %), where
the longer cycles cost more than they gain on the short grid links. No episode in this check
ends with unserved demand or deadlock. On S1, n0_0's plan does not change: its cycle is set
by the g_min floor of its lightest phase, which does not scale with demand. The episode that
had 10 unserved vehicles with the mean design (seed 6003) ends with none.

Runs already started keep the plan they started with and say so: G01r (`g01r2`) and E2r
use the mean design (FixedTime is reported there, not part of either rule).

## 2. Unserved demand and deadlock are reported separately

Finding (0013): the flag `gridlock = vehicles still waiting to enter at the end` fires when
one approach is under-served while the network flows.

Decision: every evaluation reports, per episode (`src.metrics.end_state`,
`evaluate_policy.py`):
- `unserved_end`: vehicles still waiting to enter at the end; `unserved_demand` = 1 if any;
- `in_network_end`: vehicles in the network at the end;
- `deadlock` = 1 if vehicles are in the network and none completed its trip in the last
  `evaluation.deadlock_window_s` = 300 s.

The paper says "deadlock" only for the last one. The old `gridlock` flag is kept unchanged
because E5's pre-registered rule uses it; there it means unserved demand, and the E5 record
reports deadlock beside it.

## Effect on the plan

- E5 (not yet launched): runs with the peak FixedTime and records the new fields
  (amendment in `experiments/E05_cas_grid/prereg.md`).
- E1's pre-registration will use deadlock for the safety claim and report unserved demand
  as its own outcome.
