# G02 — Baseline fidelity gate on RESCO (pre-registration)

Status: pre-registered 2026-12-17, tag `prereg-G02`, before any G02 training run. Runs on
the college server (code snapshot recorded in every run).
Plan reference: "Fidelity gate (must pass before any baseline enters a table)", item 1.

## Question

Does each learned baseline, as ported into this codebase, behave on a standard homogeneous
benchmark the way its publications report? A baseline that fails is fixed or dropped, and
the reason is recorded in a decision record (plan rule).

## Benchmarks

- RESCO `grid4x4` and `arterial4x4` (Ault and Sharon, NeurIPS 2021 Datasets and Benchmarks;
  github.com/Pi-Star-Lab/RESCO). The environment files are CC BY-NC-SA 4.0 and are kept
  outside this repository, in `D:\haplight-data\datasets\resco` (server: under
  `/scratch/user6/haplight`). No RESCO code (GPL-3.0) is copied.
- Each map ships 1,400 route files (`<map>_<k>.rou.xml`, about 1,450 trips per hour on
  grid4x4). Training episode e of iteration i uses file `k = 1 + (i · E + e) mod 1300`.
  Evaluation uses the held-out files k = 1301–1320 (n = 20). They are passed through
  `HAPLightEnv(route_file=...)`.
- The env runs as everywhere else in this study (5 s decisions, g_min, 3 s yellow), with
  `sublane_simulation=False`. RESCO vehicles use SUMO's default passenger type, which the
  env maps to the `car` class (ρ = 1), so the traffic is homogeneous. The gate checks our
  ports in our environment. It does not re-run RESCO's own code.
- Metric: mean delay per completed trip = SUMO `timeLoss` (tripinfo), RESCO's delay metric.
  Mean travel time is reported alongside.

## Methods

- Classical anchors (no training): MaxPressure (anchor of every ratio), SOTL, GreedyHAP and
  CABP. With homogeneous traffic HAP still differs from MP through μ and through the area
  estimator (x̂ from occupied area / ā, where MP counts halting vehicles); see the wiring
  notes below.
- Learned, each at the study's own budget, settings and reward (decision 0009): MPLight,
  PressLight, CoLight, Advanced-MPLight, IPPO, Com-MP and HAPLight-RL (CAS). One training
  seed per (method, map) for the gate.

## Published reference ratios r_pub = delay(method) / delay(MP)

Read from RESCO Fig. 4 (final or best performance, delay in seconds). The values are
approximate because they are read off a figure.

| method | grid4x4 | arterial4x4 | source |
|---|---|---|---|
| MPLight | ≈ 47/35 = 1.34 | ≈ 1000/820 = 1.22 | RESCO Fig. 4 |
| IPPO | ≈ 44/35 = 1.26 | ≈ 720/820 = 0.88 | RESCO Fig. 4 |
| PressLight, CoLight, Advanced-MPLight | 1.00 | 1.00 | their papers report beating MP on other benchmarks |
| Com-MP | 1.00 | 1.00 | arXiv:2610.31037 reports beating both constituents |
| HAPLight-RL | 1.00 | 1.00 | ours; same rule |

## Rule (per method and map)

1. **Learning.** Mean training return over the last 10 iterations exceeds the mean over the
   first 5 iterations (the curve moves). Com-MP is exempt from this check if its actor-valid
   fraction is below 5 % (decision 0011), and that fraction is reported.
2. **Ranking.** Let r = median over the 20 evaluation files of the method's delay divided by
   MaxPressure's delay on the same file. The method passes if r ≤ r_pub + 0.15. Delay covers
   completed trips only, so a file counts as r = +∞ for the method when (decision 0014
   definitions):
   - the method ends in deadlock;
   - it completes fewer than 95 % of MaxPressure's trips on that file (**stranded
     demand**, `gate.json` `min_tp_fraction`); or
   - it leaves demand unserved on a file where MaxPressure serves all of it.

   A file on which MaxPressure deadlocks is dropped for every method and reported. A file
   on which MaxPressure leaves demand unserved is kept. RESCO arterial4x4 is oversaturated
   under these signal rules, and every controller leaves demand uninserted there; the
   throughput condition compares the methods on those files. Throughput, vehicles in the
   network at the end, and the deadlock, unserved (method and MaxPressure) and stranded
   counts are reported beside every ratio. Both refinements were made after the smoke run
   below, before tagging.
3. A method passes the gate if it passes 1 and 2 on both maps.
4. Failure leads to a diagnosis and a fix of the port, and the gate is re-run for that
   method, with the fix in a decision record. A method that still fails is dropped from the
   tables, and the reason is recorded.
5. The classical anchors are reported, not gated. Expected order from RESCO: MP better than
   a queue-greedy controller on both maps.

## Analysis

`analysis.py` applies rules 1-3 from a manifest of each map's `evaluation.json` (one
evaluate_policy run per map, `--tripinfo-delay`, η = 0) and each method's `train_log.csv`;
constants in `gate.json` (r_pub, tolerance, learning windows, Com-MP exemption). Tests:
`tests/test_g02_analysis.py`.
`make_jobs.py --iterations N --cas-overlay <E5 choice>` writes `jobs_train.tsv` (14 runs: 7
learned methods x 2 maps, seed 0), `jobs_eval.tsv` (2 runs, after training) and the
manifest. Both arguments are required, so the job list cannot exist before the E5 record.
`run_all.sh <parallel>` runs the training queue and then the two evaluation jobs in one
server session (7 training jobs at a time, 8 environments each).

## Settled before tagging (2026-12-17)

- **Fixed-time reference.** RESCO's own fixed-time plan (`signal.yaml` `fixed_timings`) is
  not ported. The study's FixedTime controller (demand-designed plan, co-primary baseline in
  every table) is a default column of every `evaluate_policy` run, so it is evaluated on the
  same 20 held-out files and reported beside the ratios, not gated (rule 5). SUMO's own
  static program is reported in the pre-launch checks below (91.5 s on file 1301).
- **Iteration budget: 42** (decision 0020 section 3: max(40, ceil(2.5 x 16.5))). The CAS
  operating point is **C = 6** (`experiments/E05_cas_grid/cas_c6.yaml`; confirmed by the
  42-iteration re-check, 0020 section 4). Job lists: `make_jobs.py --iterations 42
  --cas-overlay experiments/E05_cas_grid/cas_c6.yaml`.
- A training run stopped by train.py's eta = 0 trend guard (exit 3, after iteration 40)
  keeps its last checkpoint, which is evaluated as is, as in E5r (decision 0020).

## Smoke run (2026-12-17, laptop, before tagging)

All 14 training jobs at 1 iteration and 2 environments, then both evaluation jobs on
files 1301-1302 (`D:\haplight-data\runs\G02_smoke`). Every job exited 0. HAPLight-RL's
training start (48 reference episodes, a random-policy control, a reward check) takes about
15 min with 2 environments. Its reward-to-queue-change correlation is +0.03 (grid4x4) and
-0.03 (arterial4x4), against -0.06 to -0.12 on S1/S2 (E05k), so the reward is a weak
per-step queue signal everywhere. The random-policy return is well below GreedyHAP's (grid
-57 vs -27.5; arterial -475 vs -385), so there is room to learn. On arterial4x4 the CAS
leaves 3.1 actions on average, and 27 % of decisions have one.

**Finding that changed rule 2.** On grid4x4 after one iteration, PressLight, CoLight and
Advanced-MPLight completed about 600 of about 1,500 trips, with about 920 vehicles still in
the network at the end. Neither decision-0014 end state fired: trips kept completing and
insertion kept up. Their delay over completed trips (16-25 s) was below MaxPressure's
(46 s), so rule 2 as drafted would have passed them. The stranded-demand condition (rule
2) closes this; `tests/test_g02_analysis.py::test_stranded_demand_counts_as_failed`.

**Second finding: arterial4x4 is oversaturated.** On files 1301-1302 every controller
ended with demand still waiting to enter: MaxPressure about 450 of about 2,480 vehicles
(1,774-1,805 trips completed), Com-MP about 400, CABP about 490, FixedTime about 1,300. The
draft dropped every file on which MaxPressure left demand unserved, which would have
emptied the arterial gate. Rule 2 now drops only files on which MaxPressure deadlocks, and
fails a method for unserved demand only where MaxPressure has none
(`test_anchor_unserved_files_are_kept`). RESCO's own MP delay on this map (≈ 820 s) also
indicates heavy congestion. With the final rule the smoke output gives: every 1-iteration
learned policy except Com-MP at +∞ (stranded or deadlocked), Com-MP at r = 0.93 (grid) and
0.87 (arterial). Com-MP's actor-valid fraction is about 4 %, so it acts mostly through its
MP constituent.

The decentralised baselines (MPLight, PressLight, Advanced-MPLight) build the shared
policy with `n_neighbours = 0`. Torch warns about the zero-width neighbour layer, which
outputs a constant by design.

## Pre-launch checks on RESCO grid4x4 (2026-12-15, held-out route file 1301, seed 0, η = 0)

Mean delay is SUMO `timeLoss` per trip.

| controller / env setting | delay s |
|---|---|
| SUMO's own static program (no TraCI) | 91.5 |
| MaxPressure, env defaults (all links of the phase at 'G') | 117.8 |
| MaxPressure, `preserve_link_states=True` | 99.2 |
| MaxPressure, preserve, all-red 0 | 93.2 |
| MaxPressure, preserve, all-red 0, 10 s decisions, g_min 10 | 130.0 |
| MaxPressure, preserve, all-red 0, 10 s decisions, g_min 0 | 66.1 |
| RESCO's published Max pressure (Fig. 4, SUMO 1.9) | ≈ 35 |

In this env, MaxPressure on RESCO is no better than a static plan. RESCO's MP beats every
other baseline.

### Gap decomposition (2026-12-15, held-out files 1301-1305, seed 0, η = 0, preserve link states)

RESCO's settings were read from its code and `signal.yaml` (not copied) and added to our env
one at a time (scratch diagnostic, not committed):

| variant | what changes | delay s (files 1301-1305) |
|---|---|---|
| V0 | study timing: 5 s steps, g_min 10, 3 s yellow + 2 s all-red, g_max 120 | 99.2, 101.1 (1301, 1305) |
| V1 | RESCO timing: 5 s steps, g_min 0, yellow 3 s then 2 s of the new green, no all-red, no g_max | 46.7, 46.9, 47.0, 46.7, 47.5 |
| V2 | V1 + yellow only on links that go red (links green in both phases stay green) | 45.9 (1301) |
| V3n | V2 + RESCO's pressure: vehicles within 200 m with speed < 0.1, unweighted (no μ), downstream = all lanes of the exit edge if it feeds a signal | 42.1 (1301) |
| V3 | V3n + RESCO's sticky "queued" flag (a vehicle that stopped keeps counting until it leaves the zone) | 42.8, 42.2, 42.3, 43.0, 42.8 |

The phase set is the same in both: the grid4x4 program's 8 green phases are RESCO's 8 phase
pairs, in the same order (checked link by link). So:

- About 53 s of the gap is timing. With g_min 10 and a clearance that uses a whole 5 s step,
  a reactive controller pays heavily on this short-link grid; the static 10 s program does
  not.
- About 4–5 s is the pressure definition (unweighted, 200 m zone, speed threshold, whole
  downstream edge) and the yellow model.
- About 7 s remains against a value read off a figure, from SUMO 1.9 and RESCO's averaging
  over trials. That is within what a port can be expected to reproduce.

The all-'G' signal model (D04) adds 18.6 s on top of V0 (117.8 vs 99.2).

### Proposed resolution (replaces the open item)

The gate runs with RESCO's timing (V1 settings, plus the changed-links-only yellow of V2,
as an opt-in env flag), with `preserve_link_states=True`, and the values live in
`configs/default.yaml` under a G02 profile. MaxPressure stays our own implementation (μ
weights, halting count), so the anchor is the same controller the study uses. The study's
own experiments keep the study timing. This tests the ports under the benchmark's own
signal rules. With these settings our MP gives about 46 s (11 s above the published ≈ 35 s;
RESCO's own pressure definition would give about 42.5 s).

### Wiring (2026-12-15)

- Overlays `resco_grid4x4.yaml`, `resco_arterial4x4.yaml` (RESCO signal rules, env profile)
  and `resco_eval.yaml` (held-out files 1301-1320 for evaluation seeds 0-19). Trainers and
  `evaluate_policy.py` take `--override` and `--net-dir`.
- Per-movement ā (`scripts/g02_abar.py`, seeds 0-2): every movement equals the car's ā
  (11.44) on both maps, as expected with one vehicle type. Files are in the RESCO run
  directories (data, not the repository).
- With the overlay, our MP on arterial4x4 file 1301 gives 377.4 s delay (1,774 trips),
  against RESCO's published ≈ 820 s. RESCO adds a 2 s all-red after phases with permissive
  turns (arterial4x4 has them; grid4x4 does not); the overlay does not. The gate uses ratios
  to our MP, so this does not block it, but it is reported.
- `evaluate_policy.py --tripinfo-delay` records mean timeLoss per episode; PressLight and IPPO
  checkpoints are now accepted (`--baseline-checkpoint presslight=… / ippo=…`). Smoke run on
  file 1302 (untrained policies): every controller runs; MP 46.35 s, CABP 41.44 s.
- **Settled (rule 2):** delay counts completed trips only, so a gridlocked policy can show a
  low delay (an untrained PressLight: 11.4 s over 132 trips, gridlocked). Proposed: an
  evaluation file on which the method gridlocks (insertion backlog at the end) counts as a
  ratio of +∞ for that file, and throughput is reported beside every ratio. Adopted in rule 2
  with the decision-0014 end states (deadlock or unserved demand), the same worst-rank logic
  as the E1 draft.
- With homogeneous traffic GreedyHAP still differs from MP through the area estimator (HAP
  uses x̂ from occupied area / ā, MP uses counts), not only through μ: 57.2 vs 46.4 s on file
  1302. The anchors' description above now says so.

## Run log

- 2026-12-17 10:01 IST: started on the server (snapshot d213e71, `run_all.sh 7`).
- 2026-12-17 ~11:19 IST: every process of the run stopped without an exit line. There was
  no reboot, and the cause is unknown (shared machine). Finished by then: grid4x4 Com-MP (42 iterations).
  Interrupted: grid4x4 MPLight, PressLight, CoLight, Advanced-MPLight (18-19 iterations),
  IPPO (16), HAPLight-RL (11); arterial4x4 MPLight (10). Each checkpoint matched its log's
  last iteration.
- 2026-12-17 18:35 IST (author: resume with a lighter load): interrupted runs continue from
  their checkpoints with the trainers' `--resume` (same run folder, log appended; the
  optimiser state is restored, the random-number streams are not, so a resumed run is not
  bit-identical to an uninterrupted one). The other runs start fresh. Same snapshot, 4
  training jobs at a time, then the two evaluations (session `haplight_g02r`; job list
  `runs/g02_resume_jobs.tsv`; interrupted logs kept as `*.log.killed-20261217`). No rule
  or setting changed.
- 2026-12-17 ~19:00 IST: stopped again, during an interactive login to the same account
  (18:56-19:00). Server use paused pending the author.

