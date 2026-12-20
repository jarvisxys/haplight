# Status

Last updated: 2026-12-19 (E6 done, 0022; G02 done, 0023 option A; E1 registered, tune stage waits for a free server)

## Where things stand
- v3 plan approved: `docs/plan/HAPLight_v3_Research_Plan.pdf`.
- Repository migrated from the v2 OneDrive folder without code changes.
  The full v2 snapshot is `D:\haplight-data\archive\HAPLIGHT_v2_2026-11-04.zip` (+ `.sha256`).
- v2 history: `docs/history/PAPER_CHANGELOG_v2.md` (evidence log), `PLAN_v2.md`, prompts, chain scripts.
- Last valid v2 checkpoints (40 iterations, seed 0, post-8x-fix):
  `D:\haplight-data\runs\v2_valid\s1_seed0_1788963312`, `...\s2_seed0_1788987398`;
  their evaluation (changelog P5-5) is in `...\v2_valid\eval\`.
- The Bengaluru v2 networks were moved to `D:\haplight-data\nets\bengaluru_v2`,
  so `tests/test_nets.py` skips until S3 is rebuilt.

## Decisions (2026-11-04)
- Code in `C:\dev\haplight`, data in `D:\haplight-data`, remote `github.com/jarvisxys/haplight`.
- No RAM upgrade. Heavy compute on the college server (RTX PRO 6000 Blackwell, 96 GB).
- Certified Action Set replaces the safety filter as the main contribution.
- Single author (Aditya Kumar) for now.

## Test suite on the new environment (2026-11-04)
- libsumo backend: **87 passed, 1 skipped** (Bengaluru net moved to D:), in 5.6 min
  (v2 environment with traci: 84 passed in 16 min). 84 ported tests + 2 reset
  regression tests + 2 backend parity tests.
- Fixed (commit `ea2807f`): stale first observation after `env.reset()` under libsumo.
  libsumo keeps context-subscription results in a process-wide cache that survives
  `close()`/`start()`; `subscribeContext()` and `unsubscribeContext()` do not clear it,
  only `simulationStep()` does. So the `reset()` observation of a second simulation in
  one process read the previous run's last-step vehicles (966 cached rows at t=0 with
  0 vehicles in a probe). `_measure()` now ignores context results until the first
  `simulationStep()` and raises if vehicles exist before it. Same bug class as v2
  changelog P4c-12.
- Regression test: `test_reset_observation_not_stale_after_previous_simulation`
  (`tests/test_measurement.py`), two simulations in one process (same env re-reset, and
  a new env); checks ground truth and equality with a fresh-process reset observation.
  Fails on the old code, passes now.
- Behaviour-neutral for production: fresh-process episodes are bit-identical with and
  without the fix (S1 and S2, GreedyHAP, eta=0.6, 60 decisions, SHA-256 of obs, rewards,
  true queues and x_hat). Valid v2 checkpoints and evaluations are unaffected.
- Side finding: before the fix, a second episode in the same process diverged for its
  whole length at eta=0.6, not only at the first observation (probably through the
  sensing-noise RNG stream; not yet confirmed). `test_episode_isolation` passed on the
  old code; its canary runs at eta=0 and records only post-`step()` observations,
  which is the likely reason. Worth extending it to eta>0 later.
- Lint: ruff reports 130 pre-existing findings in `src/env.py` and
  `tests/test_measurement.py` (v2 code); this change adds none.

## Backend parity and speed (2026-11-04, step 2)
- Parity holds exactly. `tests/test_backend_parity.py` (commit `2c90af4`) runs the same
  seeded GreedyHAP episode (600 s, eta=0.6) on traci and libsumo in fresh processes and
  requires identical per-step observations, rewards, true and sensed queues, actions,
  completed trips and metrics. Passes on S1 and S2. It also asserts the backend actually
  used, because `bootstrap_sumo()` silently falls back to traci when libsumo cannot be
  imported.
- At full length (3600 s) the benchmark found identical trajectory digests for every
  (scenario, seed) pair: 4/4 serial and 12/12 at 6 workers, seeds 0-5.
- Speed, `scripts/benchmark_backend.py`, GreedyHAP, eta=0.6, full 3600 s episodes, laptop,
  median wall-clock per episode (outputs in `results/benchmarks/`):

  | run | S1 traci | S1 libsumo | S2 traci | S2 libsumo |
  |---|---|---|---|---|
  | 1 worker, seeds 0-1 (`backend_w1_20261104_061233`) | 110 s | 35.5 s | 166 s | 48 s |
  | 6 workers, mixed, seeds 0-5 (`backend_w6_20261104_062502`) | 217 s | 66 s | 318 s | 103 s |
  | 6 workers, libsumo only, seeds 0-5 (`backend_w6_20261104_063900`) | - | 70 s | - | 104 s |

  libsumo is 3.1-3.4x faster per episode than traci in the same environment, above the
  plan's assumed 1.5-2.5x (the compute table used 2x). Under 6 workers each episode takes
  about 2x its serial time on both backends (machine contention, not traci's extra
  processes: the libsumo-only run matches the mixed run). The traci times at 6 workers
  match the v2 measurements (220-250 s S1, 340 s S2), so v2's cost was mostly the backend.
- Peak memory per episode: libsumo worker about 125-135 MB; traci worker about 95 MB plus
  about 35-40 MB for the sumo process. 6 libsumo workers need about 0.8 GB. Free RAM was
  only 1.6-1.7 GB of 7.7 GB during these runs.
- Caveats: GreedyHAP stands in for the policy (PPO adds a small forward pass and the
  update step); laptop numbers only, the college server still needs its own run.
- Open for the author: (a) whether to re-lock the compute budget with the measured 3x
  instead of 2x; (b) whether parity justifies comparing v2 (traci) results with v3
  (libsumo) results; CLAUDE.md still forbids it and was not changed; (c) whether to make
  `bootstrap_sumo()` raise instead of silently falling back to traci (a `src/` change,
  not made).

## Tools
- `scripts/system_check.py` prints hardware, package versions, whether PyTorch can use
  CUDA (laptop: no, CPU-only torch build; GTX 1650 detected but unused) and the latest
  benchmark results. Run it first on the college server.
- CPU training smoke test (2026-11-07, about 2 min): `uv run python -m scripts.train
  --scenario s1 --quick --iterations 3 --n-envs 6 --out results/smoke`.

## Certified Action Set (2026-12-15, plan step 6, first half)
- `src/cas.py`: `certified_mask(pressures, allowed, gamma, C)` and `CertifiedActionSet`
  (per-intersection masks from `info`). A_i = {phi in M_i : P(phi) >= P* - gamma*[P*]^+ - C},
  with P* the maximum over the g_min mask M_i (so the set is never empty and always holds
  the greedy action); sensed pressures only, optionally storage-aware. Stateless: no
  hysteresis, so no chattering.
- `src/controllers.py`: the weight/service-rate code of `GreedyHAP.act` moved into
  `hap_pressure_inputs()`, shared with CAS so both rank phases with identical arithmetic.
  Behaviour-neutral: full 3600 s GreedyHAP episodes on libsumo reproduce the 2026-11-04
  benchmark trajectory digests exactly (S1 and S2, seed 0).
- `configs/default.yaml`: `rl.cas` (gamma 0.2, C 0, storage_aware true). PROVISIONAL, not
  tuned; E5 chooses the operating point on validation seeds.
- `tests/test_cas.py` (12 tests): argmax in CAS; CAS(0,0) = argmax set; never empty; subset
  of M_i; nested in (gamma, C); 2000 random cases; and a 600 s S1 episode at eta=0.6 driven
  by a random CAS-constrained policy, with and without storage-aware pressure.
- Full suite: **99 passed, 1 skipped** (Bengaluru net still on D:), 4.4 min.
- Not done yet: wiring CAS into `scripts/train.py` / `ppo.py` (mask stored per step so
  PPO log-probs stay consistent; no filtered steps), and `theory/sfsim.py` (store-and-forward
  theorem checker).

## College server (2026-12-15, plan step 3)
- SSH from WSL (Ubuntu-24.04) with the WSL key; runbook `scripts/server/` (setup, push_code,
  run, pull, cleanup), address in the gitignored `scripts/server/remote.local` (the GitHub repo
  is public). Run the scripts from Windows as
  `MSYS_NO_PATHCONV=1 wsl -d Ubuntu-24.04 -- bash /mnt/c/...script.sh` (never pass `$VAR`
  inline through wsl.exe).
- Ubuntu 24.04, 96 cores, 503 GB RAM, `screen` only, SLURM down, internet available, shared
  by about 25 users. Everything HAPLight writes is under `/scratch/user6/haplight` (uv, Python
  3.12, caches, code, runs); jobs run at `nice -n 10`. `/scratch/user6/carla` is not ours.
- **Author's condition: the cores may be used, but everything must be deleted from the server
  when the work is finished** (`pull.sh`, then `cleanup.sh`). Done after P01 on 2026-12-15:
  `/scratch/user6/haplight` removed; re-create with `scripts/server/setup.sh` (about 5 min).
- Server test suite at `7c65aae`: 101 passed, 1 skipped (same as the laptop).

## CAS findings and pilot (2026-12-15, unattended session)
- Decision 0001 (`docs/decisions/0001-cas-slack-and-storage-theta.md`), from diagnostic D01
  (`scripts/cas_set_size.py`, 80 server episodes, seeds 5000-5009): S1/S2 intersections have two
  free phases; the runner-up's pressure is <= 0 in 77-95 % of decisions with P* > 0, so gamma
  is inert and C is the CAS slack. `rl.cas` defaults are now gamma 0, C 25 (provisional).
  Storage-aware pressure never engages with theta 0.15 (occupancy <= 0.50), so it equals plain
  HAP on S1/S2 until E0 revisits theta.
- `scripts/train.py --action-set {filter,cas,none}` and `scripts/evaluate_policy.py
  --action-set ...` (adds GreedyHAP-SA for CAS); experiment overlays via `--override YAML`
  (`src/config.py`), recorded with hashes in metadata.
- P01 pilot (pre-registered, tag `prereg-P01`) DONE: S1, seeds 0-2, 40 iterations, arms CAS
  C=6 / C=25 / unconstrained, evaluated on validation seeds 100-119. Gate "pilot beats greedy
  HAP" PASSES; rule 1 chose C=6 (now in the config). At eta=0.6: CAS C=6 +5.3 s median ATT vs
  greedy HAP [BCa +2.8, +8.0], 3/3 seeds, 1 gridlock vs greedy's 3/20 seeds. Caveats in decision
  0003: FixedTime is level with CAS C=6 (gains below the 2 % MPE), and C=25 is better at eta=0.
  Data: `D:\haplight-data\runs\server\P01\` (checkpoints, evaluations, logs, p01_report.json).
- Theorem checks (decision 0002, full grid 1,470 runs, `results/theory/T_20261215`):
  `src/sfsim.py` (store-and-forward simulator, greedy / adversarial-CAS /
  random-CAS policies, predicted bound (B0 + N C)/eps for isolated intersections),
  `tests/test_sfsim.py` (12 tests), `scripts/theorem_check.py` (full grid). Short runs: inside
  the capacity region adversarial CAS stays bounded, at most 22 % of the predicted bound, the
  queue grows linearly in C; above load 1 every policy diverges; gamma > 0 did not destabilise
  adversarial CAS even outside (1-gamma)Lambda in the instances tried ((1-gamma)Lambda is
  sufficient, not shown to be tight).
- E0: `experiments/E00_revalidation/prereg_DRAFT.md`, NOT launched: the v2 calibration scripts
  run several episodes per process and write back to the config, so they need the
  fresh-process fix and an author-approved decision rule first.
- Full laptop suite after these changes: 104 passed, 1 skipped (before sfsim; sfsim tests add 12).

## Author review and E0 (2026-12-15, day session)
- Decision 0004: the author kept C = 6 as provisional; the E1 operating point comes from the E5 C
  grid {0, 3, 6, 12, 25, 50} at both eta with FixedTime in the criterion. E0 approved: fix
  isolation first, run read-only, change values only through decision records, re-define theta
  relative to corrected occupancy. **FixedTime is a co-primary baseline in every table and
  pre-registration**; claims are framed around robustness, safety (gridlock) and the certificate.
- `scripts/calibrate.py` (C1/C2, now `--seeds`), `calibrate_demand.py`, `calibrate_estimator.py`:
  one SUMO episode per spawned process, read-only by default (`--write-config` / `--install`
  needed to write). C1 now measures against the minimax a_bar* (it mixed the calibrated a_bar into
  the ratio). New: `scripts/storage_occupancy.py` (D02, occupancy at v/c 0.85/0.95/1.05 with
  stress nets from `build_nets.py`), `scripts/filter_threshold.py` (B seed spread).
  `tests/test_calibration_scripts.py`; all five scripts in `test_episode_isolation`.
- `hap.storage_reference: edge | visible` (`src.controllers.storage_reference`,
  `env.storage_visible`): default still `edge`.
- E0 ran (tag `prereg-E00`, server, all exit 0; data `D:\haplight-data\runs\server\e0\`).
  Proposed decision 0005, **not applied, awaiting the author**: per_metre_width 0.55 -> 0.2533
  (v2 never calibrated it; 3-lane mu was clipped at 3.0), a_bar_calibrated.hcm 7.686 -> 8.153,
  storage_reference visible (theta 0.15: silent at nominal, 1-5 % of decisions under stress),
  spillback metrics re-based (edge-scale spillback can never fire: x_hat and true queues stop at
  the 200 m catchment), a_bar_m files replaced after a second pass. Capacities re-verified. A5
  supported 5/5. Because mu drives GreedyHAP, capacity / a_bar_m / B / occupancy need an E0b
  pass on the new constants before E5.
- E5 C grid pre-registered (`experiments/E05_cas_grid/`, analysis committed, tag at launch).
- Server cleaned again after E0 (`/scratch/user6/haplight` removed).
- Full laptop suite: 125 passed, 1 skipped.

## Decision 0005 applied, E0b, open mu question (2026-12-15, afternoon)
- Author approved 0005 and E0b/E5 with autonomy ("ask only if important"). Applied:
  per_metre_width 0.2533, a_bar_calibrated.hcm 8.153, storage_reference visible;
  `test_mp_beats_fixed_time` became a sanity test (which wins on S1 is a result).
- E0b (tag `prereg-E00b`): S1 capacity 4044 (-9.8 %, replace), a_bar_m replace, B seed-mean,
  kappa 0.947. NOT applied yet (all measured under the new mu, see below).
- Found: v2 Webster fixed-time collapses under the calibrated mu (S1 368 s). Fixed with
  critical-lane Webster, `fixed_time.webster: lane` (applied; S1 back to 235 s).
- Switches added (default off): `hap.saturation_flow.shared_lanes: split`; D03
  `scripts/movement_discharge.py`; job queue `scripts/server/queue.sh`; E5 job list ready.
- Decision 0006: with the calibrated mu, GreedyHAP is 13 % slower than FixedTime on S1 nominal
  (v2 clipped mu: level); in-network discharge (D03) does not settle which mu is right. **The
  author chose to keep the calibrated mu.** E0b values then applied (S1 capacity/nets, a_bar_m,
  storage_packing 0.947). Suite 128 passed, 1 skipped.

## E5 launched, AQL fix, reward gate (2026-12-15, evening)
- **E5 running** on the server since 13:27 IST: tag `prereg-E05C`, revision `5a3c3c1`,
  `scripts/server/queue.sh`, 9 parallel jobs, 42 jobs, output `runs/E05` (expected 10-14 h).
  Status: `scratch/srv/e05_status.sh` pattern (see server README). When it ends: pull to
  `D:\haplight-data\runs\server\E05`, check 42 `.done`, run
  `experiments/E05_cas_grid/analysis.py`, decision record for the E1 operating point, then
  `cleanup.sh` (leave `/scratch/user6/carla` alone).
- **Decision 0007 (fixed, `18f3913`):** AQL counted a stopped vehicle in a shared lane once per
  movement using the lane (1.73-1.82x on S1/S2, controller-dependent). The env's queue history
  now uses unique incoming lanes; new `aql_veh`; regression test against raw traci. All earlier
  AQL (P01, E0, E0b, E5) is old-pipeline and not comparable. E5's rule uses ATT and gridlock,
  so its choice is unaffected.
- The training reward `total_queue` (HAPLight-RL and CoLight) has the same per-movement sum.
  New form `total_queue_unique`. **G01 reward gate** pre-registered (tag `prereg-G01`,
  `experiments/G01_reward_gate/`): 9 controllers, S1/S2, eta 0/0.6, seeds 7000-7004, all forms
  scored on the same episodes; total_queue stays if rho(return, -AQL) >= 0.9 in every cell,
  otherwise switch to total_queue_unique and re-run E5 (author told first).
- **Decision 0008 (fixed):** `Pool.starmap` without `chunksize` batched several episodes per
  worker despite `maxtasksperchild=1` (hit `evaluate_policy.py`, so P01 and E5 evaluations).
  Checked bit-identical against fresh processes (env and RL paths), so no numbers change.
  All pools now pass `chunksize=1`; the isolation test enforces it.
- **G01 done (decision 0009): keep `total_queue`, E5 stands** (min rho 0.967; the 1.76x
  double count does not reorder controllers). Side findings: AQL and ATT rank controllers
  differently (rho 0.51 on S1: FixedTime has the best ATT but high AQL), so the RL reward is
  queue-aligned, not ATT-aligned; ATT is censored in gridlocked episodes (report with gridlock
  counts and medians). **Author decided: E1 reports AQL (weight units and vehicles)
  beside ATT as a primary metric**; the E1 prereg must say so.
- `build_nets.py --surge` (E4's 15-min surge from `demand.surge`; default builds unchanged).
- **E2 (H1 dose-response) running on the laptop** (tag `prereg-E02`, S2, dispersion 0-1,
  MP / GreedyHAP / FixedTime, count estimator, eta 0 primary, seeds 8000-8019, 600 episodes,
  `results/E02/`). Then `experiments/E02_h1_dose_response/analysis.py results/E02/episodes.csv`.
- E5 is slower than estimated: S2 jobs about 12.5 min per iteration (about 8 h each), so the
  grid needs about 30 h (ends around 2026-12-16 evening).

## S3, baselines (2026-12-15, late)
- **S3 = 4-signal Old Madras Road corridor (decision 0010)**, `nets/omr4`, built from OSM by
  `scripts/extract_s3_osm.py` + `build_nets.py --scenario s3` (approach-wise phasing,
  `--tls.layout incoming`, lane-gravity OD with an ASSUMED inbound share 0.6). The plan's 5 nodes
  were mislabelled (only 2 are on OMR). Picture: `D:\haplight-data\figures\s3_omr4_network.png`.
  Demand calibration (`calibrate_demand --scenario s3`, `results/s3_calib/`) was running; its
  values go into an addendum to 0010 and the config, then rebuild `nets/omr4`.
- Learned baselines' `reward_form` moved pressure_raw -> total_queue (decision 0009 plan rule).
- **CABP (decision 0011)**: `src/controllers.py::CABP`, Eq. (5) with the paper's m=2, C_inf=200,
  7.5 m per vehicle (`baselines.cabp`). Q_a from a new opt-in env channel
  `in_edge_counts=True` (unique vehicles per incoming edge, own fourth seed stream: other
  channels bit-identical, tested). `evaluate_policy.py` knows "CABP". Tests `tests/test_cabp.py`.
- **PWBP deferred** (0011): correct source arXiv:1810.11406; a faithful version needs
  per-destination density along whole links and an empirical flux model; the plan accepts CABP
  alone for the finite-storage row.
- **Com-MP adapted (0011)**: the authors' repo has NO licence, so reimplemented from the paper
  (nothing copied): `src/com_mp.py` (alpha-mix of count-MP and HAP min-max phase pressures,
  MAPPO with centralised critic, grouped log-prob, actor-invalid masking, value normaliser),
  `scripts/train_com_mp.py` (same budget/eta/isolation as other baselines), `rl_baselines.com_mp`
  config, `tests/test_com_mp.py`. Smoke-trained (2 iterations, S2/S3) and wired into
  `evaluate_policy.py --baseline-checkpoint com_mp=...`; CABP via `--add-controller CABP`.
  Pressures are clamped at 0 as in the original; MP and HAP pick different phases in only ~2 %
  of S2 decisions, so the learned mix has little room (0011 notes; possible clamp confound).

## Decision 0012: S1/S2 signal model (2026-12-15, night) -- READ FIRST
- **Bug since v2:** the env set every link of a phase to priority 'G'; S1/S2's netconvert programs
  have permissive left turns ('g'), so left-turners never yielded to opposing through traffic.
  D04 (`scripts/link_state_check.py`, `results/D04/`): with real yielding S1 is much slower and
  cannot serve its nominal demand; on S2 HAP's queue advantage over MP (AQL_veh 72 vs 153) mostly
  vanishes (89 vs 86). S3 was unaffected (approach-wise phasing).
- **Author chose option C:** S1/S2 rebuilt with approach-wise phasing (`tls_layout: incoming`,
  4 phases, all 'G'). The env now refuses programs with 'g' links unless
  `preserve_link_states=True`. All earlier S1/S2 numbers (P01, E0, E0b, G01, E2, partial E5)
  are all-G references only; never compare them with new runs.
- **E5 stopped** (9/42 jobs done; partial data `D:\haplight-data\runs\server\E05`).
  **E2 finished on all-G nets** (primary "supported" at eta 0, effect only at dispersion 1;
  superseded). The server setup is kept (re-runs pending); cleanup after the last re-run.
- **E0c done, decision 0013 applied** (tag `prereg-E00c`): capacity S1 2988.32 / S2 5736.72
  veh/h, scale_nominal 0.7840 / 1.1288, nets rebuilt; a_bar files installed for S1/S2/S3;
  kappa 0.947 -> 1.0 (R5 in band); B and D01 unchanged (C grid stays). Storage barrier is
  inert at these demands (0 % activation for MP/GreedyHAP). **Two open items for the author
  in 0013**: FixedTime "gridlock" on S1 is an insertion backlog at one side street, not a
  deadlock; FixedTime is designed on the hourly mean demand (recommend peak-period design for
  E1).
- **Decision 0014 (author):** FixedTime = Webster on peak-period flows (`FixedTime-mean` as a
  secondary column); deadlock (no trip completed in the last 300 s with vehicles inside)
  reported apart from unserved demand. Nets rebuilt (movement_demand.json has vph_peak).
- **Decision 0015:** G01 re-run keeps `total_queue` (min rho 0.983); E2 re-run: H1 **not
  supported** on the protected nets (no dispersion trend; HAP ATT 1-4 % worse than MP, PWD
  2-5.5 % better; 39-50 % lower AQL than FixedTime). Reported as a boundary (prereg).
- **E5 re-run running** on the server since about 22:50 IST: session `e05r`, tag
  `prereg-E05C-r2`, snapshot `code/1db5a6a`, 9 parallel, 42 jobs, outputs `runs/E05r`
  (expected about 30 h). When done: pull E05r, `experiments/E05_cas_grid/analysis.py
  D:/haplight-data/runs/server/E05r`, decision record with the E1 operating point (report
  deadlock/unserved beside the gridlock count, decision 0014).
- Server code: `push_code.sh --snapshot` puts HEAD in `code/<rev>` (never overwritten); start
  runs with `CODE=<rev> run.sh`. Plain `push_code.sh` refuses while sessions run.
- RESCO fidelity gate G02: (then a draft; now `experiments/G02_fidelity_gate/prereg.md`). RESCO
  data on D: (CC BY-NC-SA, not in repo). The MP gap on RESCO grid4x4 (100 s vs RESCO's ~35 s) is
  decomposed in the draft: ~53 s is timing (g_min 10 + 5 s clearance), ~4 s RESCO's pressure
  definition; ~7 s remains. Draft proposes RESCO timing (g_min 0, no all-red, env flag
  `yellow_changed_links_only`) for the gate only. Done: overlays (`resco_<map>.yaml`,
  `resco_eval.yaml`), `env_profile` config key, `--override/--net-dir` in all trainers,
  `scripts/g02_abar.py` (a_bar files in the RESCO run dirs on D:), `evaluate_policy
  --tripinfo-delay`, PressLight/IPPO evaluation. Still to do: settle the draft's open items
  (gridlocked files in the ratio; anchors' description), copy RESCO data to the server
  (`HAPLIGHT_DATA`), job list with the iteration budget from E5, tag.

## E4 pilot, drafts for E1/E3/E4/G02 (2026-12-15, late night)
- **E4 pilot D05 running on the laptop** (tag `pilot-E04`, `scripts/deadlock_pilot.py`,
  `experiments/E04_deadlock_power/pilot.md`): S1-S3 x {vc0.95, 1.05, 1.20, 1.35, 0.85+surge,
  1.05+surge} x {FixedTime, MP, GreedyHAP, GreedyHAP-SA, CABP} x seeds 7000-7005 (540 episodes,
  6 workers, about 4.5 h). Output `D:\haplight-data\runs\D05_deadlock_pilot` (episodes.csv when
  done; episodes_partial.csv meanwhile). Records 0014 deadlock/unserved, arrival gaps, and the
  storage barrier's shadow activation for theta {0.05..0.30}. Pilot rules for E4's cells are
  fixed in pilot.md; outcome goes in a decision record before E4's prereg.
- **E4 power:** n = 200 is NOT powered for 5 % vs 1 % under independence (exact McNemar power
  0.58; 0.80 needs about 300). `experiments/E04_deadlock_power/power.py --pilot` uses the
  pilot's within-pair correlation. Draft: `prereg_DRAFT.md` (n = max(300, pilot-based)).
- **E1 draft** `experiments/E01_main_comparison/prereg_DRAFT.md`: eta 0.6 primary (author may
  overrule), FixedTime co-primary, ATT and AQL families, deadlocked episodes take the worst
  rank, test seeds 2000-2029. SOTL, EfficientMP, AdvancedMP now `evaluate_policy
  --add-controller` options (`tests/test_evaluate_controllers.py`).
- **G02:** open items settled in the draft (failed files = ratio +inf, MP-failed files dropped;
  anchors' description). `analysis.py` + `gate.json` + `make_jobs.py --iterations N
  --cas-overlay <E5 choice>` (required args, so no job list before E5). Tests
  `tests/test_g02_analysis.py`.
- **UVH-26 (E3):** CC BY 4.0 dataset, Apache/AGPL weights, no published confusion matrices, so
  the kernel is measured here. Method + class mapping fixed before data:
  `experiments/E03_robustness/uvh26_kernel.md`. Downloading the validation split (5,297
  images, 16.6 GiB) and RT-DETRv2-X / YOLOv11-X weights to `D:\haplight-data\datasets\uvh26`
  (outside the repo). Next: separate GPU uv env + RT-DETR code (Apache) outside the repo, load
  weights with `weights_only=True`.
- Seed ranges in use: 100-119 validation, 2000-2029 E1 test (draft), 5000+/6000+ calibration and
  diagnostics, 7000-7005 G01 and D05, 8000-8019 E2, 9000+ E4.

## UVH-26 setup, E3/E10 drafts, CAS proof draft (2026-12-16, night)
- **UVH-26 downloaded** (val split 5,297 images, 63,497 MV boxes; RT-DETRv2-X and YOLOv11-X
  weights) to `D:\haplight-data\datasets\uvh26`. Kernel method fixed and tagged before any
  detector output (`method-uvh26-kernel`): conf 0.5 (0.3/0.7 sensitivity), one class per object,
  cardinality-first Hungarian matching at IoU 0.5, bootstrap 10,000, rows with < 100 matches
  fall back to synthetic. The paper's mAP is on a NON-public 400-image gold test set, so the
  pipeline check against its Table 7 (RT-DETR-X 0.5652) is coarse (tolerance 0.10).
- **Vision env** `vision/pyproject.toml` (GPU torch 2.7.1 cu126 + onnx/onnxruntime; venv at
  `D:\haplight-data\vision\.venv`, cache `D:\haplight-data\uv-cache`; run with
  `UV_PROJECT_ENVIRONMENT=D:/haplight-data/vision/.venv uv run --project vision ...`). RT-DETR
  code (Apache) cloned at `D:\haplight-data\vision\RT-DETR`. YOLO runs only via the
  Ultralytics CLI (its .pt pickle was inspected: only ultralytics/torch/collections globals).
  Scripts: `vision/uvh26_infer_rtdetr.py`, `uvh26_coco_check.py`, `uvh26_kernel.py`
  (tests `tests/test_uvh26_kernel.py`).
- **Inference queued** behind the D05 pilot (laptop RAM): scratchpad `uvh_pipeline.sh` waits
  for `D05_deadlock_pilot/episodes.csv`, then RT-DETR smoke + full run + COCO check, then
  YOLO. Outputs `D:\haplight-data\runs\E03_uvh26`. Then run `uvh26_kernel.py` (main env)
  and write the kernel decision record (values into `sensing.empirical`, `sensing.kernel`).
- **Sensing:** opt-in `sensing.kernel: empirical` (C = (1-eta)I + eta K_emp, per-class dropout
  eta q_c); default synthetic, RNG stream unchanged (`tests/test_sensing_kernel.py`).
- **E3 prereg draft** (`experiments/E03_robustness/prereg_DRAFT.md`): S2/S3, 2 kernels x 6 eta,
  slope of relative ATT, hierarchical bootstrap, test seeds 3000-3019. Open: metric for
  deadlocked episodes (proposal: insertion-delay ATT).
- **E10 pre-registered** (tag `prereg-E10`): `scripts/deployability.py` (in-situ latency, CAS
  time, payload bytes) + `vision/onnx_check.py`. Dry run, random weights, S1: 23,650 params,
  ONNX matches torch logits to 1.2e-7 (argmax 100 %), ONNX Runtime 0.064 ms per intersection
  (one thread), torch eager ~2 ms, CAS 0.07 ms, 160 B per intersection per 5 s. Final run needs
  E1's checkpoint.
- **Theory** `docs/theory/cas_stability.md` (draft for the author): for gamma = 0 every
  CAS-constrained policy inherits Theorem 1 with K + N C dt (the policy enters the drift only
  through sum P_i(phi_i)); sensing error, g_max override and clearance reduce to the greedy
  results. gamma > 0 (P2 positive part) is open. **Flag:** Theorem 1's comparison step with
  signed weights should be checked against Varaiya 2013 before submission.
- D05 partial result superseded by the section below.
- Seed ranges: add 3000-3019 E3 test (draft).

## D05 outcome, incident stress, D06 (2026-12-16, early morning) -- READ BEFORE E4
- **D05 finished: 0 deadlocks in 540 episodes** (all methods, S1-S3, v/c 0.95-1.35 and both
  surges; teleport off; largest completion gap 118 s; >= 71 trips in every last 300 s). Stress
  gives unserved demand (insertion backlog), not deadlock. Pilot rule 2 adds no E4 cell;
  `power.py --pilot` has no discordant pairs. theta stays 0.15 (barrier engages in <= 1.2 % of
  GreedyHAP decisions; SA vs plain greedy differ in <= 0.17 % of decisions). Decision 0016.
- **Lane-closure incident** (plan stress list, not built before): opt-in
  `HAPLightEnv(incident=...)`, `stress.incident` in the config, `src/stress.py`
  (`tests/test_stress.py`). A broken-down car in the kerb lane, 100 m before the stop line,
  1800-2700 s, on the busiest signal-to-signal link by SUMO's own routes (S1 `n0_1_n0_2`,
  S2 `n1_0_n2_0`, S3 `n3_n2`). Not a trip; seen by queue/storage measurement.
- **D06 finished (decision 0018): 0 deadlocks in 270 incident episodes** (tag `pilot-D06`).
  Rule 2 applies: no incident cell in E4, upper bounds only (D05+D06: 0/810, Wilson 0.47 %;
  per method 0/162, 2.32 %). Incident effect on ATT within -1.1 to +2.4 % per cell. On S3 the
  car is often inserted late (spot queued; median 89 s, max 1,729 s, 24/90 still present at
  3600 s), so S3 incident exposure is method-dependent; reuse needs a deterministic lane
  block (0018).
- **S3 finding for E1:** FixedTime beats every adaptive baseline on S3 (ATT 372 vs 453-484 s at
  v/c 0.95) because greedy controllers switch 25-95 % more often and lose ~10 points of green
  to 5 s clearances (one-seed diagnostic in 0016). Recorded, no change.
- **UVH-26 kernels (decision 0017).** RT-DETRv2-X: COCO check 0.655 vs paper 0.565 (pass);
  diagonal 0.936-0.999, miss 3.7-6.9 %, no fallback; values in `sensing.empirical` (default
  stays `kernel: synthetic`). YOLOv11-X (imgsz 640 = training, class map verified): same
  diagonal, miss 20-36 % (synthetic eta 0.6-1.0); not in the config. Amendments 1-3 in
  `uvh26_kernel.md` (class count from checkpoint, YOLO via save_txt in
  `D:\haplight-data\vision\yolo-venv`, conf floor 0.25, 50-image chunks because of the
  Ultralytics `is_cli` memory issue on Windows). E3 open item 5 (mild measured kernel) is
  for the author; proposal (a) + YOLO as a secondary measured arm.

## Author decisions and D07 (2026-12-16 morning) -- decision 0019
- **Safety framing A** (author): certified guarantee + "no deadlock observed" with Wilson
  bounds; H6 / stress H4 reported as not testable as deadlock-rate comparisons.
- **Spillback share** (graded metric C): `HAPLightEnv(measure_spillback=True)`, config
  `evaluation.spillback_dist_m` 10, `spillback_halt_speed_mps` 0.1, `tests/test_spillback.py`,
  recorded by `scripts/deadlock_pilot.py`. D07 smoke (30 pilot episodes,
  `D:\haplight-data\runs\D07_spillback_smoke`): ATT unchanged vs D05, no extra cost, but
  the share is ~0 everywhere (max 1.6 %, FixedTime S3 v/c 1.20). So E4 reports it without a
  hypothesis test (agent decision in 0019; the author may reverse it before the E4 tag).
- **E3 YOLO arm** (author): `sensing.kernel: empirical_yolov11x` (values in
  `sensing.empirical_yolov11x`, copied by `apply_uvh26_kernel.py --key`); E3 draft now has
  3 kernels, 16 conditions; synthetic and RT-DETR families primary, YOLO secondary.
- ~~Still open for the author~~: all decided in 0021 (2026-12-17).
- **Next:** E5r finishing on the server -> analysis + operating-point decision -> G02 -> E1
  prereg.

## E5r outcome and re-check (2026-12-16, evening/night) -- decision 0020
- **E5r done** (42 runs, rev 1db5a6a; pulled to `D:\haplight-data\runs\server\E05r`,
  `e05_report.json`). Three S1-seed-2 runs (C = 0, 6, 12) hit train.py's eta=0 trend guard
  (exit 3) after iteration 40, i.e. after full training; their final checkpoints were
  evaluated with the job's own command (session `e05r_eval`) and included.
- **Operating point C = 6** by the pre-registered rule: all CAS arms eligible, C = 6..50
  tied within MPE 5.94 s, smallest C. C = 6 beats FixedTime and GreedyHAP in all 4 cells
  (score +4.2 s). No RL gridlock; FixedTime 18/60 on S1. C = 50 scores best (+10.0) and
  beats `none` (+5.0). **Fragile:** dropping S1 seed 2 gives C = 50 (0020; author may add
  C = 50 to the re-check).
- **Budget 42 iterations** (knee rule fixed in 0020 before computing: median knee 16.5 over
  the C = 6 runs, no run censored).
- **Re-check running** (E5 amendment 2, tag `prereg-E05C-r3`): fresh 42-iteration runs of
  C = 3/6/12 x S1/S2 x seeds 0-2, session `haplight_e05k`, code snapshot 2010ac0, outputs
  `runs/E05k`, 9 parallel. **C = 50 added by the author** (amendment 3, tag
  `prereg-E05C-r4`): 6 more runs in session `haplight_e05k50` (same snapshot, 3 parallel,
  job file `runs/jobs_recheck_c50.tsv`). Confirmation rule: `analysis.py <E05k> --arms
  cas_c3 cas_c6 cas_c12 cas_c50 --keep cas_c6`. Watcher: scratchpad `srv/e05k_wait.sh` (guard exit 3 -> evaluate
  the checkpoint with the job's eval command, as for E5r: `srv/e05r_eval_start.sh` pattern).
- Then: G02 job list (`make_jobs.py --iterations 42 --cas-overlay <C>`), RESCO data to the
  server, tag, run; E1 prereg (open: training seeds 5 vs 3, eta primary).

## Re-check outcome (2026-12-17) -- decision 0020 section 4
- 24 runs (C = 3/6/12/50, 42 iterations) all exit 0, no guard stops; pulled to
  `D:\haplight-data\runs\server\E05k`, report `e05k_report.json`.
- Scores: C = 3 +2.57, C = 6 +4.37, C = 12 +5.87, C = 50 +6.95; all eligible, no RL
  gridlock/deadlock. C = 50's lead (2.58 s) < MPE 5.94 s -> **C = 6 confirmed** for E1.
  The score rises with C (S2 gap to GreedyHAP +10 s at C = 6, +31 s at C = 50); reported as
  a sensitivity result.
- Budget stays 42 (rule fixed on E5r). The re-check's C = 6 knee median is 20.5 (would mean
  52); all tails flat. **Author option:** 52 iterations before the E1 tag (+24 % compute).
- Server: E05k sessions ended; data pulled. Next: G02 at 42 iterations with C = 6.

## G02 fidelity gate (2026-12-17) -- tag `prereg-G02`
- Laptop smoke (`D:\haplight-data\runs\G02_smoke`, 1 iteration, files 1301-1302): all 16
  jobs exit 0. Two rule fixes before tagging (prereg.md "Smoke run"):
  (1) **stranded demand**: 1-iteration PressLight/CoLight/Advanced-MPLight left ~920 of
  ~1,500 vehicles in the network with no deadlock or backlog, and their completed-trip delay
  beat MP; a file with throughput < 95 % of MP's now counts as +inf (`min_tp_fraction`).
  (2) **arterial4x4 is oversaturated**: every controller leaves demand uninserted (MP ~450
  of ~2,480), so files are dropped only when MP deadlocks; unserved demand fails a method
  only where MP has none. Same stranded-demand issue proposed for E1 (open item 7).
- Fixed-time reference: our FixedTime is a default evaluation column (reported, not
  gated); RESCO's `fixed_timings` not ported.
- **Running:** session `haplight_g02`, snapshot d213e71, `run_all.sh 7` (14 training jobs,
  7 at a time x 8 envs, then 2 eval jobs), outputs `runs/G02`. Started 10:01 IST. Watcher:
  scratchpad `srv/g02_wait.sh`. When done: `pull.sh G02`, copy `manifest.json` to the run
  root, `analysis.py <root>/manifest.json --out <root>/gate`, decision record.

## G02 interrupted (2026-12-17, 11:19 IST)
- Every HAPLight process on the server (screen session `haplight_g02` and all 8 training
  jobs) stopped at about 11:19 IST, with no exit line in any log. The server was not
  rebooted, Slurm is not in use (its node is down), and another user's long-running tmux
  session survived. Cause unknown (possibly an administrator on the shared machine).
- State at the kill: grid4x4 Com-MP finished (42 it); grid4x4 MPLight/PressLight/CoLight/
  Advanced-MPLight 18-19 it, IPPO 16, HAPLight-RL 11; arterial4x4 MPLight 10; others not
  started. Checkpoints are saved every iteration, so the trainers' `--resume` continues them.
- The watcher missed it: `grep -c` exits 1 when the count is 0, and the loop took that as a
  failed ssh. Fix for future watchers: `grep -c ... || true`.
- **Resumed 18:35 IST** (author: resume, lighter): session `haplight_g02r`, snapshot d213e71,
  4 training jobs at a time from the checkpoints (`--resume`), then the 2 evaluations; run
  log in `experiments/G02_fidelity_gate/prereg.md`. Watcher: scratchpad `srv/g02r_wait.sh`
  (alive check every 30 min). When done: `pull.sh G02`, then the analysis as above.
- **Killed again at ~19:00 IST.** An interactive login to the user6 account from
  10.100.25.87 lasted 18:56-19:00; the job logs stop at 18:58-19:00 and every process is gone.
  The account appears to be shared (`~/thesis_mp`, `~/carlaCache`, `/scratch/user6/carla`
  are not HAPLight's), so another user of user6 is probably ending the jobs. **Server use is
  paused** until the author decides. Checkpoints after the resume: grid4x4 CoLight at 27
  iterations (others similar); nothing else lost.
- **Author (19:25):** user6 is shared by 2-3 students; resume when the account is free. Files
  checked at 19:28: all intact (14 GB; code snapshots, RESCO data, E5 outputs, 8 G02
  checkpoints). A VS Code server of another user of the account started ~18:58.
- Watcher `srv/g02_free_resume.sh` (scratchpad): "free" = no interactive user6 login, no
  vscode-server, no other user6 process above 5 % CPU, on 2 checks 10 min apart (log
  `/tmp/g02_free.log` in WSL). Then it rebuilds `runs/g02_resume_jobs.tsv` from the latest
  checkpoints, starts `haplight_g02r` (4 at a time, then the evals) and checks every
  10 min. If the jobs die again it stops and reports; it does not restart by itself.
- **2026-12-18:** the watcher reported "vscode busy" for 27 h. On inspection nobody had used
  user6 since 17 Dec 19:00: the only process was an idle VS Code "agent host" daemon (13 s of
  CPU in 27 h), and the check also matched its own remote shell (`pgrep -f vscode-server`).
  The check now counts VS Code as busy only when more than that one idle process exists
  (pattern `[v]scode-server`). Free on 2 checks (17:09, 17:19 UTC); **resumed 22:49 IST**,
  session `haplight_g02r`, 4 at a time: grid4x4 MPLight at 29 it, PressLight 30, CoLight 28,
  Advanced-MPLight 28; the rest follow in the queue. Watcher: background `g02_free_resume.sh`.

## Delegated decisions (2026-12-17) -- decision 0021
Author: "go with the best decisions for the research paper". Decided:
- E1: budget stays 42 (+ tail-slope under-training check); training seeds 0-4 (~395
  job-hours, ~40 h server); η = 0.6 primary, η = 0 secondary; stranded episodes (TP < 95 %
  of MP's) take the worst rank; S3 switching: no change + report-only classical run at
  min green 20 s.
- E4: unconstrained policy joins as 7th method (trained with E1, seeds 0-2); n = 100 per
  cell and method; η = 0.6 only; spillback descriptive.
- Theory wording: theorem for γ = 0 only (γ > 0 a remark); Λ with Σα = 1, claim "stable on
  int Λ", not "throughput-optimal", unless Varaiya's argument is checked; CAS full-link
  caveat stated, no design change.
- **Still to implement before the E1 tag:** stranded-demand rank in the E1 analysis,
  training-budget check, S3 min-green-20 overlay; E1 job lists after G02.

## Laptop work while G02 runs (2026-12-18, night)
- **New per-episode fields** (behaviour-neutral, nothing else changes): `att_ins` (ATT including
  SUMO insertion delay, `src/metrics.py`); `scripts/evaluate_policy.py` now stores `att_ins`,
  per-class `awt_<class>`/`n_trips_<class>` and the Gini values (E7 needs them from E1's
  episodes), and has `--only NAME...` to run a subset of controllers.
- **E3:** kernel overlays, `make_jobs.py` (38 jobs: classical once per kernel, policy per
  training seed, learned baselines on seeds 0-2, FixedTime once at eta 0), `analysis.py`
  (slopes, crossed bootstrap, Holm, OOD, kernel differences, failures), tests. Open item 1
  (metric when demand is stranded) is being settled by the **D08 pilot** (tag `pilot-E03`,
  `experiments/E03_robustness/pilot_metric.md`; laptop, 200 episodes, seeds 7100-7104,
  output `D:\haplight-data\runs\D08_e3_metric_pilot`).
- **E7:** `analysis.py` + tests; prereg draft settled (Bonferroni-level intervals, failed pairs
  excluded, E6 not a comparator, autos secondary). Tag `prereg-E07` before E1's analysis,
  after an end-to-end check that E1's evaluation output carries the new fields.
- **E5 ablations** (`experiments/E05_ablations`): draft prereg, overlays (sa_off, nbr_off,
  dr_off, csw0), job list (15 S2 trainings + 18 evaluations, reuses E1's runs), analysis +
  tests. `scripts/train.py` reads the training eta range from `sensing.train_eta_range`
  (default gives identical draws). Needs E1's `selected.json`; smoke the nbr_off and dr_off
  trainings with `--quick` before the tag.
- **D08 done (2026-12-19 00:41): outcome A.** 200 episodes, 0 stranded, 0 deadlocks, median
  insertion gap 0.15 % (S2) and 0.6 % (S3) in every cell, unchanged by noise. E3 keeps
  relative ATT as primary, att_ins as sensitivity; the E3 prereg draft is updated (crossed
  bootstrap wording, job layout and compute, stranded rule for RL computed by `analysis.py`,
  which moves att_ins into the main text for a scenario with any stranded or deadlocked
  cell). Result and `pilot_eval.py` in `experiments/E03_robustness/`. Side finding: the
  classical methods lose at most 4 % relative ATT up to eta 1.0 under either kernel, so
  their slopes are near zero and H3's directional test may show no difference.
- **evaluate_policy end-to-end smoke (2026-12-19):** S3 smoke checkpoint evaluated zero-shot on
  S2 (2 seeds, eta 0/0.6, `--only HAPLight-RL GreedyHAP`, 4 min): loads and runs across
  networks (E9 needs this), every new field written, no NaN. The output now also records
  `scenario` and `net_dir`. **E7 registered:** `experiments/E07_fairness/prereg.md`, tag
  `prereg-E07`.
- **E9 tooling:** `experiments/E09_generalisation/make_jobs.py` (10 S3 evaluation jobs from E1's
  S1/S2 checkpoints; the seed-0 job of each source re-runs GreedyHAP and MaxPressure so the
  analysis can check they equal E1's S3 file exactly) and `analysis.py` (H7 Wilcoxon + Holm,
  retained fraction with the in-domain-gain condition, part B on E4's episodes), 5 tests.
- **E5A smoke done:** nbr_off and dr_off train and checkpoint (`--quick --iterations 2`);
  nbr_off's neighbour encoder has zero inputs, dr_off trains at eta 0. E5A waits only for
  E1's `selected.json`.
- **E6 (H5, weight vector) drafted** (`experiments/E06_weight_vector/`): part 1 re-runs C1/C2
  (5 seeds) for the error budget (E0 reference: HCM eps_cal+nu 0.085, area 0.108); part 2 is a
  2x2 of weights {hcm, area} x estimator {count, area} for GreedyHAP on S1-S3, eta 0/0.6,
  seeds 4000-4029, MaxPressure per estimator, FixedTime; 1,170 episodes, no policy needed.
  Code: `src/env.py` no longer applies the HCM-fitted per-movement a_bar under area weights
  (test `test_area_scheme_abar.py`); `deadlock_pilot.py --estimator`, and its rows now carry
  estimator, weight_scheme, awt, pwd and per-class AWT. Smoke passed (4 arms). Found: the area
  estimator shares the sensing RNG, so MaxPressure's noise differs by estimator; E6 runs an
  anchor per estimator. HAPLight-RL is not in E6 (would need 4 retrained policies).
- **E6 registered** (tag `prereg-E06`) and launched on the laptop (25 jobs from `jobs.tsv`,
  6 workers, output `D:\haplight-data\runs\E06`, about 7 h), then the UVH-26 composition
  check (`uvh26_composition.py`). Analysis: `analysis.py D:/haplight-data/runs`.
- **E6 done** (decision 0022). 1,170 episodes, no deadlock. H5 trade-off supported: eps lower
  under area, nu lower under HCM (CIs separate). Control (GreedyHAP, eta 0.6): area weights ~1 %
  faster under the area estimator (equivalent on S1/S2, 'area better' on S3 with CI end -2.08 %);
  count estimator 1-3 % faster than area under HCM in all cells; interaction positive everywhere
  (HCM better under exact counts). UVH-26 frame proxy: eps 0.32-0.39 under HCM vs 0.05 simulated.
  Config unchanged (prereg rule); paper consequences listed in 0022. analysis.py table no longer
  lists FixedTime twice.
- **G02 done** (decision 0023; pulled to `D:\haplight-data\runs\server\G02`). Pass: MPLight,
  Com-MP. Fail on arterial4x4 only (stranded throughput): PressLight, CoLight, Advanced-MPLight
  (boundary hold: `total_queue` ignores the insertion backlog) and HAPLight-RL (capacity loss
  inherited from HAP, as GreedyHAP). IPPO fails both maps (near-uniform policy: 16 unshared
  policies get 1/16 of the samples). **Author chose A:** MPLight and Com-MP enter E1; the rest are
  dropped with gate results; HAPLight-RL's arterial result is a reported limit.
- **E1 registered** (tag `prereg-E01`): tune stage = 12 S1 training runs (HAPLight-RL, MPLight,
  Com-MP x 4 overlays) + 4 evaluations, `run_tune.sh 4` on the server when the account is free.
  Then `make_jobs.py select <pulled tune>`, then `main` (49 training runs, 16 evaluations). Server files still there
  (cleanup only at the very end).
- **E8 drafted** (`experiments/E08_sensitivity/`): S2/S3, eta 0.6, test seeds 6000-6029; factors:
  2W weight x0.8/x1.2 (only the RL obs sees it under the area estimator; classical must be
  identical), realised 2W share -/+10 pp, UVH-26 mix vs a uniform reference (dispersion 0), dt 10 s
  (RL retrained, seeds 0-2), bus occupancy 25/40 (PWD recomputed from `tl_sum_<class>`). 3,720
  episodes + 6 training runs. Hooks, overlays, make_jobs (net build + copy of nominal calibration),
  analysis and tests done; laptop smoke passed. Job list needs E1's selected.json; tag before E1
  results. Found: realised 2W share is 47.7 % (S2) / 51.3 % (S3), not the config's 62 % (0022 corrected).

- **E1 tune done** (2026-12-19, 15:06-18:29 IST, all 16 jobs rc=0; pulled to
  `D:\haplight-data\runs\server\E01\tune`). `selected.json` (median validation ATT, eta 0.6, s):
  HAPLight-RL lr 3e-4 / ent 0.003 (291.1; range 291.1-295.6), MPLight lr 1e-4 / ent 0.01 (287.8;
  287.8-296.7), Com-MP lr 3e-4 / ent 0.003 (290.9; 290.9-293.6). No failures. Main lists: 49
  training + 16 evaluations (`run_main.sh 9`), snapshot `code/1ab146d`; a watcher starts
  session `haplight_e01m` once the account is free on 2 checks 10 min apart.
- **E8 registered** (tag `prereg-E08`, commit 2f07eff): 6 training + 76 evaluation jobs from
  E1's selection. Runs after E1's main training (uses its checkpoints): snapshot, then
  `run_all.sh`.

- **E5A registered** (tag `prereg-E05A`): 3 seeds, 15 S2 training + 18 evaluations
  (`run_all.sh`). **E9 registered** (tag `prereg-E09`): 10 zero-shot S3 jobs (`jobs.tsv`);
  defaults kept (no joint trainer, eta 0.6 primary). Both run after E1's main training,
  together with E8, when the account is free. Still to tag: E3 (after E1 checkpoints), E4.

- **E1 main stage killed (2026-12-19, ~22:59 IST)** after 3 h 56 min. At 22:53 another user of
  the shared user6 account connected through a remote IDE server (`antigravity-ide-server`;
  invisible to `who`) and ~6 min later session `haplight_e01m` and all its jobs were gone.
  Done (rc=0): 20 of 49 training runs (all 15 S1 + S1 unconstrained 0-2, S2 Com-MP seeds 0-1).
  Interrupted mid-training with checkpoints: S2 HAPLight-RL seeds 0-3, MPLight 0-3, Com-MP 2
  (resumable with `--resume`, as G02). Not started: rest of S2, all S3, the 16 evaluations.
  Not restarted (author's rule). Future free checks must also treat any `*-ide-server`
  process of the account as busy.

- **E1 main stage resume (author: "yes, resume when the server is free", 2026-12-20):** snapshot
  `code/3d10ddc`, `run_main_resume.sh 9` (`scripts/server/resume_list.sh`: done jobs skipped,
  interrupted ones get `--resume <checkpoint>`, earlier logs kept as `NAME.log.partN`), session
  `haplight_e01m2`, started by a watcher after 2 free checks 10 min apart (free check now also
  counts IDE servers). Resumed runs are not bit-identical to uninterrupted ones (sampling RNG
  not checkpointed), as in G02; a train_log row may repeat if a kill fell between the row and
  the checkpoint, so curves keep the last row per iteration.

- **E1 resumed 2026-12-20 16:55 IST** (session `haplight_e01m2`). **At 20:36 IST the server
  refused our SSH key** (publickey offered, rejected; password not set up): the key appears to
  have been removed from user6's `authorized_keys`. Progress since 16:55 unknown; the author
  must restore the key (WSL `~/.ssh/id_ed25519.pub`) before anything can be checked or pulled.

- **E3, E4 registered** (tags `prereg-E03`, `prereg-E04`, 2026-12-20). E3: 38 jobs (learned:
  MPLight S2+S3, Com-MP S2; seeds 0-2; HAPLight-RL 5 seeds). E4: theta stays 0.15; 3 jobs x
  2,100 episodes. **Every experiment is now registered.**
- **`experiments/run_post_e1.sh`**: one server session for all work after E1 (E8 net build;
  training E5A + E8; then, only if all 49 E1 training runs are done, evaluations E4, E3, E8,
  E5A, E9, longest first). Before launch, check that no `runs/<name>.done` from an earlier
  run shares a name with these jobs (queue.sh would skip it).

- **Paper tables (`scripts/report.py`, plan: no hand-typed numbers):** reads each experiment's
  analysis CSVs and writes booktabs fragments to `results/paper_tables/` (E1 main per scenario
  at eta 0.6 and 0 + hypotheses, E3 slopes, E4 pooled/cells, E5A, E6 budget/control, E7, E8,
  E9, G02 gate); tables with missing inputs are skipped. Built now: e6_budget, e6_control,
  g02_gate. E1 analysis gains `e01_levels.csv` (median/IQR per method; the prereg's main-table
  levels). E3 analysis now writes `e03_<table>_<metric>.csv` (att and att_ins no longer
  overwrite each other). 0022 addendum: per-seed totals overlap (HCM 0.096 vs area 0.108), so
  no lower-total claim; H5 verdict unchanged.

## Next steps (plan Sec. 15)
1. ~~Fix the stale first observation after `reset()` under libsumo~~ (done 2026-11-04).
2. ~~Backend parity test and per-episode speed benchmark~~ (done 2026-11-04).
3. ~~Confirm the college server's CPU cores, RAM, OS and access method~~ (done 2026-12-15).
4. E0 re-validation (C1/C2 seeded, capacity, a_bar, filter B).
5. ~~Download UVH-26 to `D:\haplight-data\datasets`~~ (done 2026-12-16).
6. ~~Implement CAS with tests, wire it into training, store-and-forward theorem checker~~
   (done 2026-12-15: `src/cas.py`, `scripts/train.py --action-set cas`, `src/sfsim.py`).
7. ~~P01 CAS pilot on S1~~ (done 2026-12-15, gate passed, decision 0003).
8. ~~Author review of 0001-0003 and the E0 draft~~ (decision 0004). ~~E0~~ (done, decision 0005).
9. ~~Decision 0005, E0b, mu question~~ (done, 0006). E5 running; G01 reward gate; then E1 at
   the chosen C with the gated reward. E4 needs the 15-min surge
   variant built and FixedTime demand files for stress nets (`build_nets.py --demand-scale`).
10. Not isolated yet (not used by E0): `scripts/h1_evidence.py`, `calibrate_sublane.py`,
    `measure_decision_rate.py`, `measure_lc_runtime.py`, `validate_reward.py`; fix before reuse.
11. ~~S3 rebuild~~ (0010, calibrated). UVH-26 download.
12. After 0012: E0c -> 0013 -> E5 -> G01 -> E2 on the protected nets; then E1 prereg (AQL beside
    ATT, FixedTime co-primary, CABP + Com-MP + learned baselines after G02).
