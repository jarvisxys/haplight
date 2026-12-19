# E8 — Sensitivity (pre-registration)

Status: **registered 2026-12-19** (tag `prereg-E08`), before any E1 test-seed result was
seen. It uses E1's trained HAPLight-RL checkpoints, so it runs after E1's main training.

Plan reference: E8, "Δt ∈ {5, 10}, B or C, ±20 % equivalency, 2W ±10 pp, bus occupancy;
sensitivity figure". The values live in `configs/default.yaml` `sensitivity`.

## Question

How much does HAPLight-RL's advantage over GreedyHAP, MaxPressure and FixedTime change when
one modelling choice moves away from its nominal value? The experiment does not test a
hypothesis. It reports, for each parameter, whether the advantage stays within the MPE of its
nominal value.

## Factors (one at a time; everything else at nominal)

| factor | levels (nominal first) | what changes | retrain? |
|---|---|---|---|
| two-wheeler equivalency (controller side) | ×1.0, ×0.8, ×1.2 (`sensitivity.equivalency_perturbation`) | the active weight of the two-wheeler class in every HAP pressure and in the RL observation; traffic is unchanged | no (deployment mis-specification) |
| two-wheeler share (traffic side) | realised share nominal, −10 pp, +10 pp | demand files only (see "Composition" below) | no |
| UVH-26 composition (traffic side; decision 0022 item 4) | uniform reference, UVH-26 | demand files only (see "Composition" below) | no |
| decision interval Δt | 5 s, 10 s (`sensitivity.decision_interval_s`) | every controller decides every 10 s; a switch spends 5 s on clearance and 5 s on green | HAPLight-RL yes (seeds 0-2, E1's selected setting, 42 iterations) |
| bus occupancy | 35, 25, 40 (`sensitivity.bus_occupancy`) | only the passenger-weighted delay (PWD); no controller reads occupancy | no (metric only, from the nominal episodes) |
| CAS slack C | covered by E5 (C ∈ {0, 3, 6, 12, 25, 50}, decision 0020) | not re-run | — |
| filter threshold B | not applicable: the filter is an ablation (E5), not the method | — | — |

The equivalency factor perturbs the two-wheeler weight only (`Fleet.rho`). The plan names it
as the most contested value in the literature.

**Where the equivalency factor acts.** The production estimator is the area estimator:
x̂ = occupied area / ā, with ā kept at its nominal calibration. It does not use ρ. So under
this factor:
- GreedyHAP, MaxPressure and FixedTime see identical inputs and must reproduce their nominal
  episodes exactly (invariance check). GreedyHAP reads only x̂ and ŵ.
- HAPLight-RL sees ρ through one observation feature, the count-weighted running-vehicle term
  û (`env._build_obs`).
- The weight-unit metrics (AQL in weight units) change by definition and are not compared.

E6's weights contrast is the much larger version of this factor for the HAP pressure itself:
two-wheeler weight 0.5 vs 0.228, −54 %, under each estimator (decision 0022). E8 therefore
measures the policy's sensitivity, and E6 bounds the pressure's.

### Composition

- **Realised vs config shares.** With composition dispersion 0.5 (H1's nominal), each OD
  pair's mix is half the config shares and half a local or arterial archetype
  (`build_nets.py`). The traffic's realised mix is therefore not the config shares.
  Flow-weighted (`realised_mix.py`), the nominal realised mix is:

  | | two-wheelers | cars | autos | buses | trucks |
  |---|---|---|---|---|---|
  | S2 | 47.7 % | 29.3 % | 9.0 % | 7.8 % | 6.2 % |
  | S3 | 51.3 % | 27.7 % | 9.0 % | 6.6 % | 5.4 % |

  The factors are defined on the realised mix.
- **Two-wheeler ±10 pp:** config two-wheeler share 0.42 or 0.82 (nominal 0.62 ∓ 0.20, other
  classes rescaled in proportion; `comp_2w42.yaml`, `comp_2w82.yaml`). At dispersion 0.5 this
  moves the realised share by exactly ∓10 pp (checked: S2 37.7 / 57.7 %, S3 41.3 / 61.3 %).
- **UVH-26:** the UVH-26 mix cannot be reached at dispersion 0.5: the arterial archetype alone
  holds more buses than UVH-26. So this factor is a pair at dispersion 0, where every OD has
  the same mix:
  - UVH-26 shares (`comp_uvh26.yaml`; realised 2W 48.7, car 21.5, auto 16.5, bus 3.7,
    truck 9.6 %);
  - a uniform reference at the scenario's own realised nominal mix (`comp_uniform_s2.yaml`,
    `comp_uniform_s3.yaml`).

  Its Δ is UVH-26 minus the uniform reference, which isolates the mix from the dispersion
  change.
- **Deployment stays nominal.** Each perturbed network is built with
  `build_nets.py --override <overlay>` into its own folder. The nominal folder's
  `a_bar_per_movement.json` (estimator calibration) and `movement_demand.json` (FixedTime
  design) are then copied in. Every controller is therefore calibrated and designed for the
  nominal traffic, and only the traffic changes. The build step checks that `*.net.xml` equals
  the nominal one apart from its header.
- **Load.** Vehicles per hour stay the same, so a heavier mix is a heavier load. Each
  condition's MaxPressure throughput and ATT are reported, so the load shift can be read.

## Design

- **Scenarios:** S2 and S3 (the same as E3: the mixed grid and the Bengaluru corridor).
  Production demand, **η = 0.6** (E1's primary cell).
- **Methods:** HAPLight-RL (E1 checkpoints, training seeds 0-4; for Δt = 10 the retrained
  seeds 0-2), GreedyHAP, MaxPressure and FixedTime (co-primary, decision 0004). Learned
  baselines are not in E8.
- **Test seeds:** 6000-6029 (n = 30, used by no other experiment), the same in every
  condition, so every perturbed episode is paired with its nominal episode.
- **Episodes:**
  - Conditions without retraining: nominal, 2 equivalency, 2 two-wheeler share, uniform
    reference and UVH-26 = 7 per scenario. Per condition: HAPLight-RL 5 × 30 + classical
    3 × 30 = 240, so 1,680 per scenario and 3,360 in total.
  - Δt = 10 per scenario: HAPLight-RL 3 × 30 + classical 90 = 180, so 360 in total, plus
    6 training runs.
  - Everything is `evaluate_policy` with one fresh process per episode.

## Outcome and analysis

- **Quantity per condition:** the median paired relative ATT improvement of HAPLight-RL over
  each comparator, (ATT_comp − ATT_RL) / ATT_comp. Pairs are (training seed, test seed). The
  interval is a hierarchical BCa bootstrap (training seeds, then test seeds;
  `evaluation.bootstrap_resamples`).
- **Sensitivity:** Δ = improvement(perturbed) − improvement(nominal), paired on (training
  seed, test seed), with the same bootstrap.
  - For Δt = 10 the policy differs (retrained), so Δ uses training seeds 0-2 in both
    conditions.
  - For UVH-26, Δ is against the uniform reference (above), not against the nominal
    condition.
- **Verdict per (factor level, comparator, scenario):**
  - "robust" if Δ's 95 % interval lies inside ±MPE (`evaluation.mpe_att_relative`, 2 %);
  - "sensitive" if the interval lies entirely outside ±MPE;
  - "unclear" otherwise.
  - The sign of the perturbed improvement (CI above 0, below 0, or straddling) is reported
    beside each verdict.
- **Failed episodes:** a deadlock, or throughput below 95 % of MaxPressure's on the same
  seed and condition (E1's rule), takes the worst rank. The improvement is then computed on
  worst-rank values as in E1. Deadlock and unserved-demand counts are reported with Wilson
  intervals.
- **Bus occupancy:** PWD of every method at occupancies 25, 35 and 40, from the nominal
  episodes. Its share of each method's PWD is reported, and the ranking of methods by PWD is
  checked at each occupancy.
- **Invariance checks (pipeline):**
  - MaxPressure and FixedTime do not read the weight vector, so their episodes under the
    equivalency factor must equal their nominal episodes exactly (as in E6).
  - The nominal condition's classical columns use the same code and seeds as the other
    conditions.
- **Secondary:** AQL in vehicles, throughput and two-wheeler AWT, the same way.
- **Figure:** one tornado-style panel per scenario. It shows the improvement over GreedyHAP
  and over FixedTime at each level, with the ±MPE band around the nominal value.

## Interpretation fixed in advance

- A "sensitive" verdict is reported as a limit on the claim, not followed by re-tuning.
- If the advantage over FixedTime changes sign under the UVH-26 composition, the paper's
  Bengaluru claims are qualified accordingly.

## Closed before commit

1. **Implement:**
   - ~~Hooks~~ (2026-12-19; `tests/test_e08_hooks.py`):
     - `fleet.equivalency_perturbation` (config default 0.0, read by `Fleet.from_config`;
       the default fleet is unchanged);
     - `build_nets.py --override`;
     - per-class time-loss sums `tl_sum_<class>` in `metrics.compute` and in
       `evaluate_policy`'s stored keys, so PWD at any occupancy is
       Σ occ·tl_sum / Σ occ·n_trips.
   - ~~Overlays~~: `equiv_m20`, `equiv_p20`, `comp_2w42`, `comp_2w82`, `comp_uvh26`,
     `comp_uniform_s2`, `comp_uniform_s3`, `dt10`.
   - ~~Jobs and analysis~~:
     - `make_jobs.py`: `build OUT` makes the perturbed nets with the copy step and the
       net.xml check; the default stage writes 6 training and 76 evaluation jobs
       (3,720 episodes) from E1's `selected.json`.
     - `run_all.sh`.
     - `analysis.py`: the paired Δ with E1's hierarchical bootstrap, failures kept as ±∞,
       verdicts, the invariance check, bus-occupancy PWD, failure counts and load.
     - `tests/test_e08_analysis.py`: 6 tests.
     - Laptop build check (2026-12-19): every perturbed net.xml equals the nominal one apart
       from its header, and the realised mixes match the targets above.
2. ~~Smoke run~~ (2026-12-19, laptop, `D:\haplight-data\runs\SMOKE_E08`). S2, seed 9950,
   η 0.6, an E5 C = 6 checkpoint standing in for E1's. Every run exits 0:
   - nominal;
   - `equiv_p20`: GreedyHAP, MaxPressure and FixedTime are identical to nominal, so the
     invariance holds; HAPLight-RL changes (ATT 304.2 vs 305.4 s);
   - `comp_uvh26` from the built net folder;
   - `dt10` evaluation, and a 1-iteration Δt = 10 training run.

   The `tl_sum_<class>` keys are stored. No deadlock.
3. ~~Tag~~: job lists generated from E1's `selected.json` (HAPLight-RL: learning rate
   3 × 10⁻⁴, entropy 0.003) on 2026-12-19, before E1's main stage produced any result.

## Run

On the server, from a snapshot of the tagged commit, after E1's main training has finished:
`CODE=<rev> bash scripts/server/run.sh e08 bash experiments/E08_sensitivity/run_all.sh <parallel>`
(build, then the 6 training runs, then the 76 evaluations). Started only when the shared
account is free.

