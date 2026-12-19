# E1 — main comparison (pre-registration)

Status: **registered 2026-12-19**, tag `prereg-E01`, after every item under "Open before
commit" was closed by a decision record (last: G02, decision 0023). Nothing had been run
before the tag except the smoke runs listed below. Numbers come from `configs/default.yaml`
or from the overlays in this folder.

Framing (decision 0004, author): FixedTime is a co-primary baseline in every table; the
claims are robustness, safety (deadlock) and the certificate, not only mean ATT on S1.
AQL is reported beside ATT (author, 2026-12-15).

## Design

- **Scenarios:** S1 (`nets/arterial5`), S2 (`nets/grid4x4`), S3 (`nets/omr4`, decision 0010);
  protected approach-wise phasing (0012), calibration 0013.
- **Sensing:** η ∈ {0, 0.6}. **Primary cell: η = 0.6** (the noisy-sensing setting the method
  targets; P01 and E5 also used it); η = 0 is reported with the same tests as secondary
  (decision 0021: measured detectors sit at η-equivalents of 0.58-1.0, 0017).
- **Methods**
  - Classical: **FixedTime** (Webster on peak-period flows, `fixed_time.design_flow: peak`,
    0014; co-primary), FixedTime-mean (secondary column), MaxPressure, GreedyHAP,
    GreedyHAP-SA, CABP (0011); SOTL, Efficient-MP, Advanced-MP (`baselines.classical`;
    `evaluate_policy.py --add-controller`).
  - Learned: **MPLight and Com-MP**, the two that passed G02 (decision 0023). A learned
    baseline enters a table only after it passes G02. PressLight, CoLight-variant and
    Advanced-MPLight (failed on arterial4x4 through a boundary hold that `total_queue`
    rewards under oversaturation) and IPPO (near-uniform policy at the shared budget, failed
    both maps) are listed with their gate results and are not trained. S3 trains only
    `baselines.learned_s3` as declared a priori (IPPO, MPLight, Advanced-MPLight,
    HAPLight-RL), minus the dropped methods: MPLight and HAPLight-RL.
  - Ours: HAPLight-RL with the CAS at E5's operating point (γ = 0, C = 6, decision 0020; confirmed by the 42-iteration re-check, 0020 section 4).
    The unconstrained policy is an E5/H4 ablation, not an E1 column.
- **Training:** every learned method, ours included, gets the equal tuning grid
  (learning rate {1, 3} × 10⁻⁴ × entropy {0.01, 0.003}; overlays `tune_*.yaml`) on S1 with
  training seed 100 (no main run uses it), selected per method on validation seeds 100–119
  at η = 0.6 by the lowest median ATT, a deadlocked or stranded episode counting as +∞; ties
  go to the config default (3 × 10⁻⁴, 0.01) (`make_jobs.py tune` / `select`). The selected
  setting is used on S1–S3; iteration budget max(40, 2.5 × post-fix knee) = **42** (knee 16.5, decision 0020);
  training η ~ U[0, 0.6]; training seeds `evaluation.seeds` (0–4; decision 0021, about 40 h
  of server time). The unconstrained policy (`--action-set none`) is trained on S1–S3 with
  seeds 0–2 at the same budget and selected hyperparameters, for E4 only (0021).
- **Test seeds:** 2000 – 2000 + `evaluation.main_episodes_per_seed` − 1 (2000–2029; used by
  no other experiment). Every method runs the same test seeds; pairs are
  (training seed, test seed) for learned methods and test seed for classical ones (a
  classical episode is paired with each training seed's episode on the same test seed).
- One fresh process per episode; one code revision and config hash for the whole run;
  college server, libsumo.

## Metrics

- **Primary:** ATT (completed trips) and AQL (weighted stopped queue, decision 0007),
  each its own family. MPE: `evaluation.mpe_att_relative` (2 %) and `mpe_aql_relative` (5 %).
- **Safety (decision 0014):** deadlock (vehicles in the network and no trip completed in the
  last `evaluation.deadlock_window_s`) and, separately, unserved demand (vehicles still
  waiting to enter; count and mean number).
- **Secondary:** AQL in vehicles, AWT, throughput, PWD, ATT including insertion delay
  (travel time + `depart_delay` per completed trip), per-class AWT (E7 uses the same runs),
  CAS set size and single-phase rate, vehicles in the network at the end.
- **Training-budget check (0021):** per learned method and scenario, the Theil-Sen slope of
  `mean_return` over the last 10 iterations with its 95 % CI; a method whose median run's
  CI lies above zero is reported as possibly under-trained at the shared budget.
- **S3 switching sensitivity (0021, report only, no test):** the classical adaptive
  controllers (MaxPressure, GreedyHAP, GreedyHAP-SA, CABP, SOTL, Efficient-MP, Advanced-MP)
  on S3 with `signal.min_green_s` 20, same test seeds, η = 0.6.

## Hypotheses and tests

Per scenario, primary cell η = 0.6:

- **H2a (vs GreedyHAP)** and **H2c (vs FixedTime, co-primary):** HAPLight-RL is better by at
  least the MPE. Supported in a scenario when the one-sided Wilcoxon signed-rank test on
  paired differences is significant after Holm, **and** the median paired relative
  improvement is ≥ MPE.
- **H2b (vs each learned baseline that passed G02):** HAPLight-RL is better (Holm-adjusted
  one-sided Wilcoxon, no MPE requirement).
- **Family:** one Holm family per (scenario, η, metric), containing every comparison of
  HAPLight-RL in that cell and metric: every other column of the table, classical and
  learned, not only the hypothesis comparators (the conservative reading). Effect size: matched-pairs rank-biserial.
  Interval: hierarchical BCa bootstrap of the median relative difference (training seeds,
  then test seeds within; `evaluation.bootstrap_resamples`).
- **Deadlocked or stranded episodes in ATT/AQL tests:** a method's episode that ends in
  deadlock, or whose throughput is below 95 % of MaxPressure's on the same test seed
  (stranded demand, 0021), takes the worst rank (+∞ difference against it); two such
  episodes in a pair tie and drop out.
  Unserved demand does not change the rank; it is reported beside ATT, and the
  insertion-delay ATT is the sensitivity check for it.
- **Safety:** deadlock counts per method and cell with Wilson 95 % CIs; McNemar on paired
  deadlock events, HAPLight-RL vs each comparator (descriptive at nominal demand; the
  powered test is E4).
- Refutations are reported as such. A scenario where H2c fails is framed through
  robustness, safety and the certificate (0004), never by dropping the scenario.

## Reporting

Main table: method × (ATT, AQL, deadlock, unserved) per scenario at η = 0.6, FixedTime and
FixedTime-mean as columns in every table; the η = 0 table in the appendix; effect sizes and
BCa CIs for every comparison of HAPLight-RL.

## Open before commit

1. ~~E5 decision record~~: C = 6, budget 42 (0020; budget kept, 0021 item 1).
2. ~~G02 outcome~~: MPLight and Com-MP pass; the others are dropped (decision 0023).
3. ~~Training seeds~~: 0–4 (0021 item 2).
4. ~~Wire SOTL, Efficient-MP, Advanced-MP into `scripts/evaluate_policy.py`~~ (done,
   `tests/test_evaluate_controllers.py`).
5. ~~Primary η~~: 0.6 (0021 item 3).
6. ~~Worst-rank rule shared with G02~~ (G02 prereg rule 2; E1 above).
7. ~~Stranded demand~~: adopted (0021 item 4).
8. ~~Implement~~: `analysis.py` (tests, worst rank incl. stranded, safety, budget check,
   S3 min-green table; `tests/test_e01_analysis.py`), `make_jobs.py` (tune / select / main),
   overlays; trainers accept `--scenario s3`. ~~Smoke~~ (2026-12-17, laptop,
   `D:\haplight-data\runs\E01_smoke`): the S3 training jobs (HAPLight-RL, unconstrained,
   MPLight, Advanced-MPLight, IPPO; 1 iteration) and both S3 evaluation commands (test seeds
   2000-2001) exit 0, and `analysis.py` runs on the output. `evaluate_policy.py` now creates
   its output folder (the min-green run failed without it). Job lists after G02.

## Run

- Stage `tune` (server, snapshot of the tagged commit): `run_tune.sh 4` runs `jobs_tune.tsv`
  (HAPLight-RL, MPLight and Com-MP x 4 overlays on S1, training seed 100, 42 iterations) four at
  a time, then the 4 validation evaluations (`jobs_tune_eval.tsv`). Estimated time: about 1.6 h
  per S1 run, so about 5 h for training plus about 1 h for evaluation. Started only when the
  shared account is free.
- Stage `select`: `make_jobs.py select <pulled tune folder>` writes `selected.json` (committed).
- Stage `main`: `make_jobs.py main` writes the training and evaluation lists. With two learned
  baselines that is 49 training runs (S1 and S2: 3 methods x 5 seeds; S3: 2 x 5; unconstrained
  9) and 16 evaluations, about half the compute estimated in decision 0021.
