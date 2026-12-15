# 0007 — AQL counted stopped vehicles in shared lanes more than once (FIXED)

Date: 2026-12-15. Found while preparing the reward gate (G01), which ranks controllers by
−AQL.

## Finding

`env._queue_history`, the input to `metrics.compute()["aql"]`, was
`sum(info["true_queues"][i].values())` per intersection. `true_queues[i][mv]` sums the
stopped vehicles on every lane movement `mv` may use. Turns share lanes 0 and 2 with the
three-lane through movement (S1: 40 of 60 incoming lanes are shared by 2 movements; S2: 128
of 192). A stopped vehicle in a shared lane was therefore counted once per movement using
that lane.

Measured on 1200 s episodes (seed 0, η = 0), ratio of the old per-intersection value to the
unique-lane count, averaged over steps:

| Scenario | GreedyHAP | FixedTime |
|---|---|---|
| S1 | 1.731 | 1.819 |
| S2 | 1.794 | 1.811 |

The ratio depends on the controller and the network, so the old AQL is not a constant
rescaling and can reorder controllers whose queues sit in different lanes.

## Fix

- `HAPLightEnv._measure()` now computes, per intersection, the weighted stopped queue and
  the stopped vehicle count over the unique incoming lanes (`_approach_lanes`), each vehicle
  once. They are in `info["true_queue_total"]` and `info["true_queue_total_veh"]`.
- `true_queue_history()` returns the unique weighted queue; the new
  `true_queue_veh_history()` returns it in vehicles.
- `metrics.compute()` reports `aql` (weight units, unique) and the new `aql_veh` (vehicles,
  unique, when `queue_veh_history` is passed). `evaluate_policy.py`, `validate_reward.py`
  and `rl_baselines.py` pass it; `aql_veh` is in `evaluate_policy.METRIC_KEYS`.
- Regression test `tests/test_measurement.py::test_queue_history_counts_shared_lanes_once`
  checks both totals against raw traci lane queries on S1 and S2 and checks that the
  per-movement sum still exceeds the unique count by more than 1.2x, so it would have caught
  the old behaviour.

## What is not changed

- Per-movement quantities (`true_queues[i][mv]`, x̂, w, pressure, μ, the storage barrier
  and the spillback metrics) are per movement by definition. A movement's queue is the queue
  in the lanes it may use, which is what max-pressure and HAP need. The storage barrier
  compares a movement's queue with that movement's storage, which is built from the same
  lanes, so the ratio is consistent.
- Reward form `total_queue` still sums per movement. It is HAPLight-RL's own training
  reward (`rl.reward.form`) and CoLight's, so it weights a stopped vehicle in a shared lane
  twice. It is a defined training signal, not a reported metric, and P01 and E5 trained on
  it. It is not changed here. The reward gate (G01, pre-registered separately) tests it
  against the unique AQL alongside a unique-lane variant `total_queue_unique`. Which form
  E1 uses, and whether E5 must be re-run, is decided from G01 in a new record.

## Consequences

- Every `aql` produced before this commit is on the old pipeline and is not comparable with
  new values (research rule: never compare across measurement pipelines). This covers P01
  (decision 0003), the E0/E0b reports and the E5 grid now running on the server
  (revision `5a3c3c1`).
- E5's decision rule uses ATT and gridlock only, so the E1 operating point it selects is
  unaffected. Its AQL columns are reported as old-pipeline and are not used.
- ATT, throughput, gridlock, PWD and the Gini metrics are untouched.
