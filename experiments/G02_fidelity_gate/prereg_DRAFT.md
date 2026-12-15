# G02 — Baseline fidelity gate on RESCO (pre-registration DRAFT)

Status: DRAFT, not tagged. It becomes `prereg.md` and is tagged `prereg-G02` when the runner
exists and has passed a smoke run. Planned launch: on the server after E5 finishes.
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
  CABP. With homogeneous traffic HAP differs from MP only through μ.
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
   MaxPressure's delay on the same file. The method passes if r ≤ r_pub + 0.15.
3. A method passes the gate if it passes 1 and 2 on both maps.
4. Failure leads to a diagnosis and a fix of the port, and the gate is re-run for that
   method, with the fix in a decision record. A method that still fails is dropped from the
   tables, and the reason is recorded.
5. The classical anchors are reported, not gated. Expected order from RESCO: MP better than
   a queue-greedy controller on both maps.

## Not decided yet (to settle before tagging)

- Whether to also run RESCO's own fixed-time plan (signal.yaml `fixed_timings`) as a
  reference column.
- Iteration budget: the plan's max(40, 2.5 × post-fix knee). It is set from the E5 learning
  curves before tagging.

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
other baseline. Known differences:

- The signal-state model: all links of the phase at priority 'G'; see D04.
- A 5 s clearance (3 s yellow + 2 s all-red) that takes a whole decision step.
- g_min counted from the leftover green after a switch.
- MP pressure from halting vehicles only (RESCO/Chen et al. count approaching vehicles).
- The SUMO version (1.27 vs 1.9).

The gate compares methods by their ratio to our own MaxPressure, so the ports are still
tested like for like. But the absolute gap must be explained, or the env settings for the
gate changed, before this draft is tagged. This is an open item for the author.
