# E1 — main comparison (pre-registration DRAFT)

Status: **draft, not a pre-registration.** It becomes `prereg.md`, is committed and tagged
`prereg-E01` only after the items under "Open before commit" are closed by decision records.
Nothing here has been run. Numbers come from `configs/default.yaml` or are placeholders
marked ⟨…⟩.

Framing (decision 0004, author): FixedTime is a co-primary baseline in every table; the
claims are robustness, safety (deadlock) and the certificate, not only mean ATT on S1.
AQL is reported beside ATT (author, 2026-12-15).

## Design

- **Scenarios:** S1 (`nets/arterial5`), S2 (`nets/grid4x4`), S3 (`nets/omr4`, decision 0010);
  protected approach-wise phasing (0012), calibration 0013.
- **Sensing:** η ∈ {0, 0.6}. **Primary cell: η = 0.6** (the noisy-sensing setting the method
  targets; P01 and E5 also used it); η = 0 is reported with the same tests as secondary.
  ⟨author may overrule: both η primary, doubling the Holm families⟩
- **Methods**
  - Classical: **FixedTime** (Webster on peak-period flows, `fixed_time.design_flow: peak`,
    0014; co-primary), FixedTime-mean (secondary column), MaxPressure, GreedyHAP,
    GreedyHAP-SA, CABP (0011); SOTL, Efficient-MP, Advanced-MP (`baselines.classical`;
    `evaluate_policy.py --add-controller`).
  - Learned: IPPO, MPLight, PressLight, CoLight-variant (single-hop), Advanced-MPLight,
    Com-MP. **A learned baseline enters a table only after it passes G02** (fidelity gate);
    one that fails is listed with its gate result. S3 trains only `baselines.learned_s3`
    (IPPO, MPLight, Advanced-MPLight, HAPLight-RL; declared a priori).
  - Ours: HAPLight-RL with the CAS at E5's operating point (γ = 0, C = 6, decision 0020; confirmed by the 42-iteration re-check, 0020 section 4).
    The unconstrained policy is an E5/H4 ablation, not an E1 column.
- **Training:** every learned method, ours included, gets the equal tuning grid
  (learning rate {1, 3} × 10⁻⁴ × entropy {0.01, 0.003}) on S1, selected on validation seeds
  100–119; iteration budget max(40, 2.5 × post-fix knee) = **42** (knee 16.5, decision 0020);
  training η ~ U[0, 0.6]; training seeds `evaluation.seeds` (0–4) ⟨or 0–2 if the compute
  estimate exceeds the plan's weeks 6–8; decided before the tag, not after any result⟩.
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
  CAS set size and single-phase rate.

## Hypotheses and tests

Per scenario, primary cell η = 0.6:

- **H2a (vs GreedyHAP)** and **H2c (vs FixedTime, co-primary):** HAPLight-RL is better by at
  least the MPE. Supported in a scenario when the one-sided Wilcoxon signed-rank test on
  paired differences is significant after Holm, **and** the median paired relative
  improvement is ≥ MPE.
- **H2b (vs each learned baseline that passed G02):** HAPLight-RL is better (Holm-adjusted
  one-sided Wilcoxon, no MPE requirement).
- **Family:** one Holm family per (scenario, metric), containing every comparison of
  HAPLight-RL in that scenario and metric. Effect size: matched-pairs rank-biserial.
  Interval: hierarchical BCa bootstrap of the median relative difference (training seeds,
  then test seeds within; `evaluation.bootstrap_resamples`).
- **Deadlocked episodes in ATT/AQL tests:** a method's episode that ends in deadlock takes the
  worst rank (+∞ difference against it); two deadlocked episodes in a pair tie and drop out.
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

1. ~~E5 decision record~~: C = 6, budget 42 (0020); C = 6 confirmed by the re-check (0020
   section 4). Author option before the tag: budget 52 instead of 42 (the re-check's knee
   median is 20.5; 0020 section 4).
2. G02 outcome: which learned baselines pass the fidelity gate.
3. Training seeds 5 vs 3 from a compute estimate on the server (load is shared).
4. ~~Wire SOTL, Efficient-MP, Advanced-MP into `scripts/evaluate_policy.py`~~ (done,
   `tests/test_evaluate_controllers.py`).
5. Author: η = 0.6 as the single primary cell, or both η primary.
6. The worst-rank rule for deadlocked episodes is also proposed for G02's open item
   (gridlocked files in the ratio); settle both the same way.
7. **Stranded demand** (found in the G02 smoke, 2026-12-17): a policy can leave most of
   its vehicles in the network without deadlock (trips still completing) and without
   unserved demand, and then ATT over completed trips looks good. G02 counts a file with
   throughput below 95 % of MaxPressure's as failed. Proposed for E1: an episode with
   throughput below 95 % of MaxPressure's on the same test seed (not FixedTime's, which
   gridlocks on S1) takes the worst rank, like a
   deadlocked one, and vehicles in the network at the end are reported beside ATT.
