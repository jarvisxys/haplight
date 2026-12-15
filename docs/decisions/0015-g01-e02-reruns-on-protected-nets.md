# 0015 — G01 and E2 re-runs on the protected nets: outcomes

Date: 2026-12-15. Status: recorded (pre-registered rules applied; no value changes).
Context: decisions 0012 (protected phasing), 0013 (recalibration). The all-'G' runs (0009,
first E2) are superseded references.

## G01 reward gate (tag `prereg-G01-r2`, run from snapshot adf654e)

The first launch (f6f75cd) ran all 180 episodes but lost its output: `--out` was a
directory where the script expects the CSV path. The relaunch differs only in that path and
an up-front check of it (`reward_gate.py`). It used the mean-flow FixedTime (before 0014);
FixedTime is one of the 9 controllers ranked, not part of the rule.

Spearman ρ between mean return and −mean AQL over the 9 controllers:

| form | S1 η 0 | S1 η 0.6 | S2 η 0 | S2 η 0.6 | passes (≥ 0.9 everywhere) |
|---|---|---|---|---|---|
| total_queue | 0.983 | 1.000 | 1.000 | 1.000 | yes |
| total_queue_unique | 1.000 | 1.000 | 1.000 | 1.000 | yes |
| served_pressure | 0.513 | 0.563 | 0.479 | 0.563 | no |
| pressure_raw | 0.513 | 0.597 | 0.479 | 0.563 | no |
| pressure_all | −0.160 | −0.210 | −0.378 | −0.261 | no |

**Rule 2: `total_queue` stays the training reward; E5 stands.** The E5 re-run was launched
after this (tag `prereg-E05C-r2`, snapshot 1db5a6a). Output and report:
`D:\haplight-data\runs\server\G01r\` (`g01_report.json`).

## E2 — H1 dose-response (tag `prereg-E02-r2`, revision 51d7beb)

600 episodes, S2, dispersion d ∈ {0, 0.25, 0.5, 0.75, 1}, count estimator. It used the
mean-flow FixedTime and κ = 0.947 for the reported spillback (both before 0013/0014;
neither enters the rule). r = (Q_MP − Q_HAP) / Q_MP, positive favours HAP; median [BCa 95 %].

| η = 0 | d 0 | d 0.25 | d 0.5 | d 0.75 | d 1 |
|---|---|---|---|---|---|
| AQL (vehicles) | −0.025 [−0.045, −0.020] | −0.030 | −0.069 | −0.076 | −0.048 |
| AQL (weight units) | +0.034 [+0.012, +0.050] | +0.036 | +0.005 | −0.009 | +0.025 |
| ATT | −0.009 | −0.010 | −0.031 | −0.042 | −0.032 |
| PWD (person-weighted delay) | +0.032 | +0.055 | +0.031 | +0.019 | (see report) |

Page's trend test: p = 0.999 (vehicles), 0.997 (weight units); at η = 0.6, 0.25 and 0.059
(Holm 0.12). **Primary verdict: H1 not supported** at η = 0 (and at η = 0.6). The d = 0 values
lie inside ±5 %, as required, but there is no increasing trend with dispersion.

What the run does show:
- HAP trades vehicle throughput for person-weighted delay: ATT 1–4 % worse than MP, PWD
  2–5.5 % better, at every level. That is the objective HAP weights by design.
- Against FixedTime, HAP's AQL is 39–50 % lower at every level.
- No spillback at this demand (reported spillback is untestable here, as the prereg
  anticipated). FixedTime ends with unserved demand in 6 (d 0.75) and 8 (d 1) episodes.

The all-'G' E2 had found the primary "supported" (effect only at d = 1). On the protected
nets that effect is gone, so it was an artefact of the signal model (decision 0012).

## Consequence for the paper

H1, as a dose-response claim, is reported as a boundary of the contribution (prereg). This
is consistent with decision 0004's framing: the paper's claims rest on robustness, safety
(deadlock) and the CAS certificate, not on HAP beating MP on mean queues at nominal demand.
The person-weighted-delay gain is reported as what HAP's weighting buys and what it costs.
