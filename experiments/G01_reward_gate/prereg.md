# G01 — Reward gate before E1 (pre-registration)

Committed and tagged `prereg-G01` before any full run. Smoke runs (300 s episodes, one seed)
were used only to check the script.

## Question

Does HAPLight-RL's training reward rank controllers the way the paper's metrics do? The
reward has been `rl.reward.form: total_queue` since v2 (P4-3/P4-4, one seed, five
controllers). Decision 0007 found that this form sums per movement, so a stopped vehicle in
a shared lane counts once per movement using the lane, while the corrected AQL counts it
once. P01 and E5 trained on `total_queue`. This gate decides whether that reward stands.

## Design

- Script `scripts/reward_gate.py` (fresh process per episode). Analysis
  `experiments/G01_reward_gate/analysis.py`, committed with this file.
- Controllers (9): FixedTime (lane Webster), SOTL, MaxPressure, EfficientMP, AdvancedMP,
  GreedyHAP, GreedyHAP-SA, Random (uniform legal phase), Random-CAS (uniform inside the
  certified set at the configured γ = 0, C = 6).
- Scenarios S1 and S2; η ∈ {0, 0.6}; seeds 7000–7004 (used by no other experiment);
  full 3600 s episodes; configuration `configs/default.yaml` at the tagged revision.
- 180 episodes. Each episode scores every form in `src.env.REWARD_FORMS` on the same
  trajectory: `total_queue`, `total_queue_unique` (decision 0007), `served_pressure`,
  `pressure_raw`, `pressure_all`. The return is train.py's: per-intersection sum over the
  episode, averaged over intersections, switching penalty included.

## Measure

Per cell (scenario × η), take the mean over the 5 seeds of each controller's return and
AQL. ρ is Spearman's rank correlation, over the 9 controllers, between mean return and
−mean AQL. AQL is the paper's metric: weighted stopped queue, each vehicle once
(decision 0007).

## Rule

1. A form **passes** if ρ ≥ 0.9 in all four cells.
2. If `total_queue` passes, it stays the training reward and E5 stands.
3. If `total_queue` fails and `total_queue_unique` passes, the reward becomes
   `total_queue_unique` through a decision record. E5 trained on the old reward, so E5 is
   re-run before E1; the author is told before the relaunch.
4. If neither passes, no training run starts. The full table goes to the author with the
   form with the highest minimum ρ over cells named as the candidate.
5. The other three forms are reported for information and are not candidates here
   (`pressure_all` is known to be wrong-signed; the pressure forms were rejected for
   HAPLight in v2).

## Reported, not part of the rule

- ρ of each form against −ATT, −AQL in vehicles, and throughput. Throughput ρ is shown only
  in cells where the controllers' mean throughputs spread by at least 1 % of their mean.
- Gridlock counts per controller and cell. ATT counts only completed trips, so it is
  biased low for gridlocked episodes; the gridlock column is the check on that.
- ρ between −AQL and −ATT, which says whether the paper's two main metrics agree.
- The per-intersection ratio of the old movement-sum queue to the unique queue, from the
  two `total_queue` returns.

## Amendment: re-run on the protected nets (2026-12-15, before the re-run's launch)

Decision 0012 (author's option C) rebuilt S1 and S2 with protected phasing; decision 0013
recalibrated them (E0c). The first G01 (all-'G' 2-phase nets, decision 0009) is kept as a
superseded reference. The re-run uses this prereg unchanged (controllers, seeds, η, forms,
measure, rule) on the server (`jobs_r2.tsv`, output `runs/G01r/`), after 0013 is complete and
before the E5 re-run, so that rule 3 is known before E5's compute is spent. Tag
`prereg-G01-r2`.
