# E9 — Generalisation (H7): pre-registration

Status: **registered 2026-12-19** (tag `prereg-E09`), while E1's main stage was still
training: before any E1 S3 result existed (part A reuses E1's S3 episodes) and before E4 was
run (part B reuses E4's episodes). Plan reference: H7 ("a policy trained on S1+S2 transfers zero-shot to S3 (and S4)
and retains its sign of advantage over greedy HAP"; paired; report the retained fraction of
the in-domain gain), E9 ("zero-shot S3/S4, unseen demand profiles").

## Scope decisions (agent, delegated; for the author to reverse)

- **S4 is cut** (plan cut order, item 1).
- **No joint S1+S2 training.** `scripts/train.py` trains on one scenario; a joint trainer is
  new code and a new training budget. Part A instead transfers the S1-trained and the
  S2-trained policies separately, which answers the same question with two sources and costs
  only evaluation. The paper states the deviation.
- **Unseen demand = E4's stress conditions.** Training saw the nominal two-peak demand at
  v/c ≈ 0.85 only. E4 already runs the policy at v/c 0.95, 1.05 and 1.05 with a 15-min
  surge, beside GreedyHAP, on paired seeds. Part B analyses those episodes' ATT; no new
  episodes. (E2's composition-dispersion levels are a further unseen-demand axis, reported
  descriptively from E2.)

## Part A: zero-shot scenario transfer

- **Episodes:** E1's HAPLight-RL (CAS) checkpoints trained on S1 and on S2 (training seeds
  0–4), evaluated on S3 with E1's test seeds 2000–2029 at η ∈ {0, 0.6}, the CAS overlay
  (C = 6) and S3's network, `--only HAPLight-RL`. The policy is per-intersection with
  movement-level inputs and padded neighbour slots, so it runs on any network. Smoke
  (2026-12-19, laptop): the 1-iteration S3 smoke checkpoint ran zero-shot on S2 (16
  intersections, 2 seeds, η 0 and 0.6) with every output field written.
- **Pipeline check:** the training-seed-0 job of each source also runs GreedyHAP and
  MaxPressure; the analysis stops unless their episodes equal E1's S3 file exactly, so the
  cross-file pairing compares one pipeline.
- **Comparators (from E1's S3 files, same seeds, paired):** GreedyHAP and the S3-trained
  HAPLight-RL (in-domain).
- **H7 test:** per source (S1, S2) and η, d = ATT(GreedyHAP) − ATT(zero-shot) over (training
  seed, test seed) pairs; failed episodes take the worst rank (E1's rule); one-sided Wilcoxon
  (zero-shot better), Holm over the two sources within each η. η = 0.6 is primary. H7 is
  supported for a source when Holm p < α and the median relative improvement is positive.
- **Retained fraction:** F = (G − Z) / (G − I) with G, Z, I the median ATT of GreedyHAP,
  zero-shot and in-domain over the pairs where none of the three failed; hierarchical
  bootstrap percentile interval (training seeds, then test seeds). Reported only where the
  in-domain gain G − I has a 95 % interval above 0 (otherwise F is undefined and the text
  says so).
- Also reported: AQL, deadlock and unserved counts per arm.

## Part B: unseen demand (E4 episodes)

- Per E4 cell (S1–S3 × {vc0.95, vc1.05, vc1.05+surge}), η = 0.6, n = 100 paired seeds:
  d = ATT(GreedyHAP) − ATT(HAPLight-RL), worst rank for failed episodes, median relative
  difference with E1's hierarchical BCa interval (groups: the E1 checkpoint, seed mod 5),
  one-sided Wilcoxon, Holm over the 9 cells.
- "Retains its sign of advantage" in a cell when the Holm-adjusted test is significant; the
  nominal-demand comparison is E1's (H2a).

## Compute

Part A: 2 sources × 5 training seeds × 30 seeds × 2 η = 600 S3 episodes, plus 240 for the
pipeline check; 10 jobs. Part B: none.

## Implementation

`make_jobs.py` (10 jobs, `jobs.tsv`, `manifest.json`; checkpoints from E1's paths) and
`analysis.py <runs root>` (root holds `E01/`, `E04/`, `E09/`; tests
`tests/test_e09_analysis.py`): `e09_a_tests.csv` (H7), `e09_a_retained.csv` (F and the
in-domain gain), `e09_a_arms.csv` (ATT, AQL, deadlock and unserved counts per arm),
`e09_b_tests.csv` (part B).

## Settled before commit (delegated)

1. No joint S1+S2 trainer: the two sources are transferred separately (scope decisions above).
2. η = 0.6 is primary in part A, as in E1 (decision 0021); η = 0 is reported beside.

## Run

On the server after E1's main training, from a snapshot of the tagged commit:
`scripts/server/queue.sh experiments/E09_generalisation/jobs.tsv <parallel>` (10 jobs).
