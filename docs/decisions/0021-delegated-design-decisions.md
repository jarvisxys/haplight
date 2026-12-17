# 0021 — Design decisions delegated by the author (E1, E4, theory wording)

Date: 2026-12-17. The author delegated the open items: "go with the best decisions for the
research paper". The agent made each decision below, before any E1 or E4 run and before
either pre-registration is tagged. Each one takes the option that a reviewer can least
fault: the pre-registered rule over a late change, more replication where it is cheap, and
the weaker claim where a proof step is unchecked. The author can reverse any of them before
the matching tag.

## E1

1. **Iteration budget stays 42.** It is the pre-registered rule applied to E5r (0020
   section 3). The re-check's knees (median 20.5, which would mean 52) are reported in 0020
   section 4. Every C = 6 run's training curve is flat at the end (no tail slope CI above
   zero), so a larger budget is not expected to change the ranking. Changing the budget
   after seeing a second knee estimate would be a post-hoc choice. **Added check
   (pre-registered in E1):** for every learned method and scenario, E1 reports the
   Theil-Sen slope of `mean_return` over the last 10 iterations. If a method's median
   training run has a slope CI above zero, the paper states that the method may be
   under-trained at the shared budget.
2. **Training seeds 0-4 (five).** Compute estimate from the E05k runs (42 iterations,
   server under shared load): S1 1.6 h and S2 4.7 h per training run (median); S3 is
   assumed to cost as much as S2. Per training seed: S1 7 methods (11 h), S2 7 methods
   (33 h), S3 4 methods (19 h), about 63 job-hours. Five seeds cost about 315 job-hours,
   three seeds about 190. Adding the tuning grid (4 configurations x 7 methods on S1, about
   45 job-hours) and the unconstrained policy for E4 (item 6, about 33 job-hours) gives
   about 395 job-hours for five seeds. At about 10 concurrent jobs that is about 40 hours of
   server time, against about 27 hours for three seeds. The hierarchical bootstrap resamples
   training seeds, and three seeds give it too few units. Five seeds cost about half a day
   more.
3. **Primary cell η = 0.6; η = 0 is secondary**, with the same tests and its own Holm
   families. The paper's claim is robustness to sensing error. The measured UVH-26 kernels
   (0017) put real detectors at synthetic-dropout equivalents of 0.58-1.0 (YOLOv11-X) and
   misclassification equivalents up to 0.11, so η = 0.6 is a realistic operating condition,
   not a stress case. Making both cells primary would double the Holm families and cost
   power without adding a claim.
4. **Stranded demand.** In the ATT and AQL tests, an episode whose throughput is below 95 %
   of MaxPressure's on the same test seed takes the worst rank, as a deadlocked episode
   does. MaxPressure is the reference because FixedTime itself gridlocks on S1. Vehicles in
   the network at the end are reported beside ATT. The reason is the G02 smoke run (G02
   prereg): a policy can strand most of its demand without deadlock and still show a low
   ATT over completed trips.
5. **S3 baseline switching: no design change, plus one reported sensitivity.** All methods
   keep the shared signal rules (10 s minimum green, 5 s decisions, 5 s clearance; 0016).
   E1 adds a secondary, report-only run: the classical adaptive controllers (MaxPressure,
   GreedyHAP, GreedyHAP-SA, CABP, SOTL, Efficient-MP, Advanced-MP) on S3 with
   `signal.min_green_s` 20, on the E1 test seeds at η = 0.6. It shows how much of
   FixedTime's S3 advantage comes from the slot-based baselines' switching rate. It needs
   no training. It changes no primary comparison and has no test.

## E4

6. **The unconstrained policy joins E4 as a 7th method.** Under safety framing A (0019)
   deadlock rates are not compared. But the CAS caveat below names a route by which a CAS
   policy could be less storage-safe than greedy HAP-SA, and H4's stress half needs the
   unconstrained policy as its comparator. It is trained like HAPLight-RL (same budget 42,
   E1's selected hyperparameters, `--action-set none`) on S1-S3, with training seeds 0-2.
   It is an ablation, so three seeds are enough. E4 reports it descriptively: deadlock
   counts with Wilson bounds, unserved demand, and the spillback share's paired mean
   difference against the CAS policy with a bootstrap CI. It is not an E1 column.
7. **E4 n = 100 episodes per cell and method.** With no deadlock expected (D05/D06:
   0/810), n is set by the Wilson upper bound wanted: 3.7 % per cell and method, and 0.43 %
   pooled over the 9 cells. Larger n buys little: n = 200 still gives 1.9 % per cell.
8. **E4 runs at η = 0.6 only.** Same primary cell as E1. Deadlock risk comes from demand and
   storage, not from sensing noise.
9. **Spillback stays descriptive in E4** (confirms the agent decision in 0019): the D07
   share is about 0 everywhere (max 1.6 %), so a hypothesis test would have no power.

## Theory wording (paper, after the experiments)

10. **γ > 0:** the theorem is stated for γ = 0, the operating point. γ > 0 is a remark with
    the numerical evidence (0002: no instability at γ = 0.3) and is not claimed.
11. **Σα = 1:** the capacity region Λ is defined with Σ_φ α_{iφ} = 1 (the signal always
    shows some phase; clearance is handled by the frame argument). The claim is "strongly
    stable on int Λ", not "throughput-optimal". The net-service region need not be the
    stabilisable region. Upgrading the wording needs Varaiya's (2013) natural-region
    argument, checked against the published proof before submission.
12. **CAS full-link caveat:** no design change (excluding zero-headroom phases from the CAS
    would invalidate E5's basis). The paper states the caveat: Prop. C4(b) holds for CAS
    policies only in states with P* > C. E4's comparison with the unconstrained policy and
    GreedyHAP-SA (item 6) is the empirical check.
