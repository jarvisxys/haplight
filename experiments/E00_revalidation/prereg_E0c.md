# E0c — E0 on the protected-phasing S1/S2 nets (pre-registration amendment)

Written and committed 2026-12-15 before launch; tag `prereg-E00c`. Cause: decision 0012
(author's choice C). S1 and S2 are rebuilt with approach-wise phasing (`--tls.layout
incoming`, 4 phases per intersection), so every quantity E0b measured on the 2-phase nets
is measured again. C1/C2 use a single-approach rig with its own protected signal string;
they are unaffected and are not repeated.

## Stage 1: capacity (server)

- E0-K: `calibrate_demand.py --scenario s1 --extra-seeds 4 --workers 12 --out results/e0c/capacity_s1.json`
- E0-K: the same with `--scenario s2` (`capacity_s2.json`)

Rule R1 (as in E0): the capacity is the mean throughput over the plateau scales; scale_nominal
and scale_surge are recomputed for v/c 0.85 and 1.05. The values are applied to the config
through decision record 0013 without a further author review. The 2-phase values are not
comparable, so E0's "replace only if outside the band" test does not apply here: the new
values always replace the old ones. S1 and S2 nets are then rebuilt at the new
scale_nominal.

## Stage 2: on the rebuilt nets (server)

Same commands, seeds and rules as `prereg.md`, with output under `results/e0c/`:

- E0-A: `calibrate_estimator.py --seeds 0 1 2 3 4 --scenarios s1_arterial s2_grid s3_omr` (rule R2: ā_m
  files). S3 has no installed file yet (decision 0010), so its file is installed as measured.
  This line was amended before stage 2 launched.
- E0-B: `filter_threshold.py --seeds 0 1 2 3 4` (R4: B)
- E0-S: `storage_occupancy.py --seeds 6000 6001 6002 6003 6004 --vcs 0.85 0.95 1.05` (R5/R6: κ and
  the occupancy check)
- D01: `cas_set_size.py --drivers greedy --seeds 5000 ... 5009 --etas 0 0.6`. Records the new
  pressure scale and the number of phases with positive pressure. The E5 grid (decision 0004)
  stays fixed.

Results go to decision record 0013 and are applied without a further author review. The
author delegated this on 2026-12-15 ("go with the best decisions, ask only if important")
and chose option C in 0012.

## Then

In order:

1. E5 is re-run on the new nets (same prereg, new revision).
2. G01 (reward gate) is re-run. Its rule decides whether `total_queue` stays.
3. E2 is re-run (same prereg).

The all-G runs (partial E5, G01, E2, P01, E0/E0b) are kept under `runs/` as superseded
references and are never compared with the new runs.
