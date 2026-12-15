# 0008 — Pool chunking reused worker processes across episodes (FIXED, no numerical effect)

Date: 2026-12-15. Found when the first G01 launch ran far slower than expected.

## Finding

The research rule is one fresh process per episode. Every script set
`Pool(..., maxtasksperchild=1)`, and `tests/test_episode_isolation.py` checked only that.
But `maxtasksperchild` counts tasks, and `Pool.map` / `starmap` without `chunksize` batch
`ceil(len(jobs) / (4 × workers))` jobs into one task. Whenever a script had more than four
jobs per worker, each worker process ran several episodes in a row.

Affected in practice (jobs > 4 × workers):

- `scripts/evaluate_policy.py`: P01 evaluations, and E5's evaluation phase now running on the
  server at revision `5a3c3c1` (200 episodes on 8 workers, so 7 per process).
- The first G01 launch (180 episodes on 6 workers, 8 per process). It was stopped after about
  45 min and its partial output discarded.
- Possibly earlier v2 and E0-era runs of the other scripts with large job lists.

Training was not affected: `train.py` dispatches one rollout per environment
(`n_envs` jobs on `n_envs` workers, chunk size 1) and uses `apply_async` elsewhere. The
`calibrate*.py` scripts already passed `chunksize=1`.

## Does it change any number?

Checked directly, comparing an episode run third in a reused process with the same episode in
a fresh process:

| Path | Earlier episodes in the same process | Result |
|---|---|---|
| `reward_gate.episode_job`, S1, GreedyHAP, seed 7000, η 0.6 | Random (seed 7001, η 0.6), FixedTime (7002, η 0) | identical (every metric) |
| same, S2 | same | identical |
| `evaluate_policy.run_episode`, S1, HAPLight-RL (P01 C = 25 checkpoint), CAS, seed 101, η 0.6 | HAPLight-RL (seed 100, η 0.6), GreedyHAP-SA (100, η 0) | identical (every metric) |

Since the libsumo stale-cache fix (2026-11-04), an episode leaves no state that the next one
reads, and the evaluated policy is deterministic. So P01 and E5 evaluation results stand. The
violation was procedural, not numerical.

## Fix

- Every `pool.map` / `starmap` in the scripts listed in `SCRIPTS_WITH_PER_EPISODE_POOLS` now
  passes `chunksize=1`.
- `test_fresh_process_per_episode_dispatch` now also fails on any `map` / `starmap` / `imap`
  call in those scripts without `chunksize=1`. Checked to fail on the old
  `evaluate_policy.py`.
- G01 is re-run from the fixed revision. Its pre-registration is unchanged, so no new tag is
  needed beyond recording the revision in the G01 manifest.

## Consequence for E5

E5's evaluations run on the old revision (several episodes per process). By the check above
they are numerically the same as fresh-process runs. Decision records that cite them say so
and point here.
