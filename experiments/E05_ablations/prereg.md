# E5 ablations: pre-registration

Status: **registered 2026-12-19** (tag `prereg-E05A`), after E1's tuning stage wrote
`experiments/E01_main_comparison/selected.json` (HAPLight-RL: learning rate 3 × 10⁻⁴,
entropy 0.003) and before any ablation run. Plan reference: E5 ("CAS / filter / none; (γ, C) grid; storage-aware off;
neighbours off; domain randomisation off; IPPO; reward forms; c_sw = 0"). The (γ, C) grid
is done (decisions 0001, 0020); IPPO is an E1 column; reward forms were compared by the G01
gate (decision 0009: every pressure form failed, `total_queue` kept), which the paper cites
as the reward ablation. This file covers the rest.

## Question

Which components of HAPLight-RL carry its performance on S2? Each variant removes or
replaces one component, with everything else equal to E1's HAPLight-RL.

## Design

- **Scenario:** S2 (plan). **Training seeds:** 0–2 (plan: 3; cut order allows 2).
- **Equal budget:** E1's 42 iterations, 8 parallel episodes, E1's selected tuning overlay
  for HAPLight-RL and the CAS overlay (C = 6, decision 0020). One variant changes one
  setting:

| variant | change | how |
|---|---|---|
| filter | v2 safety filter instead of the CAS | `--action-set filter` |
| none | no action set (g_min mask only) | E1's unconstrained S2 runs (seeds 0–2), evaluated here |
| sa_off | CAS on plain HAP pressure, not storage-aware | `abl_sa_off.yaml` |
| nbr_off | no neighbour features | `abl_nbr_off.yaml` (`rl.obs.n_neighbours` 0) |
| dr_off | no domain randomisation: trained at η = 0 | `abl_dr_off.yaml` (`sensing.train_eta_range` [0, 0]) |
| csw0 | no switching cost in the reward | `abl_csw0.yaml` (`rl.reward.c_switch` 0) |

  `scripts/train.py` now reads the training η range from `sensing.train_eta_range`; the
  default [0, 0.6] gives the same draws as the former literal (checked).
- **Evaluation:** E1's test seeds 2000–2029 at η ∈ {0, 0.6}, HAPLight-RL column only, with
  the variant's own overlay and action set. The full method is E1's S2 HAPLight-RL on the
  same training seed and test seeds (paired); MaxPressure for the stranded rule comes from
  the same E1 file.
- One fresh process per episode (`maxtasksperchild=1`, `chunksize=1`).

## Outcomes and analysis

Per variant, η and metric (ATT, AQL): d = M(variant) − M(full), positive when removing the
component made things worse; relative d / M(full).
- Failed episodes (deadlock, or throughput below 95 % of MaxPressure's on the same seed;
  E1's rule, decision 0021) take the worst rank against the arm that failed; both failed =
  tie, dropped.
- Two-sided Wilcoxon signed-rank on the worst-rank values; Holm over the 6 variants within
  each (η, metric) family; matched-pairs rank-biserial; median relative difference with
  E1's hierarchical BCa interval (training seeds, then test seeds).
- Failure counts per arm with Wilson intervals.
- **Reading, fixed in advance:** a component "contributes" in a cell when the Holm-adjusted
  test is significant and the median relative difference is positive and at least the MPE
  (ATT 2 %, AQL 5 %). A significant negative difference is reported as the component
  hurting in that cell. Otherwise "no detectable effect". The η = 0.6 cells are primary for
  dr_off (its purpose is robustness to noise); η = 0 is reported beside.

## Implementation

`make_jobs.py` (15 training jobs, 18 evaluations, manifest.json), `analysis.py`
(`e05a_ablations.csv`), tests `tests/test_e05a_analysis.py`.

Smoke (2026-12-19, laptop, `--quick --iterations 2`, S2, 2 environments): nbr_off and dr_off
both train and checkpoint. nbr_off builds the neighbour encoder with zero inputs (its output
is the bias alone, so the policy receives no neighbour information; the evaluation passes
the same overlay so the network shapes match). dr_off draws η from U[0, 0], i.e. 0 in every
training environment; the training-time GreedyHAP reference episodes keep η ~ U[0, 0.6]
(a diagnostic only, not used in training). sa_off and csw0 change a config value read by
code E1 already runs.

## Run

On the server, from a snapshot of the tagged commit, after E1's main training (the
evaluations reuse E1's S2 runs):
`CODE=<rev> bash scripts/server/run.sh e05a bash experiments/E05_ablations/run_all.sh <parallel>`
(15 training runs, then 18 evaluations). Started only when the shared account is free.

## Compute

15 S2 runs × about 4.7 h (E1 estimate at 42 iterations) ≈ 70 job-hours, plus 18
evaluations × 60 episodes. Server, alongside or after E1.

## Settled before commit

1. Three training seeds (0–2), the plan's number. E1's S1 tuning runs took about 1.1 h each,
   under the 1.6 h estimate, so the server time allows it.
2. The filter variant uses the v2 filter's validated settings (`rl.filter`), which were
   calibrated before decision 0012's signal model; the variant is reported as "the v2 filter
   as configured", not re-tuned.
