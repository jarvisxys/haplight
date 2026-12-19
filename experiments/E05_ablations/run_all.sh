#!/usr/bin/env bash
# E5 ablations on the server: the 15 training runs, then the 18 evaluations (queue.sh has no
# dependencies; the evaluations need E1's S2 runs). Started by scripts/server/run.sh from the
# snapshot's root:
#   CODE=<rev> bash scripts/server/run.sh e05a bash experiments/E05_ablations/run_all.sh <parallel>
set -u
par=${1:-4}
bash scripts/server/queue.sh experiments/E05_ablations/jobs_train.tsv "$par"
bash scripts/server/queue.sh experiments/E05_ablations/jobs_eval.tsv "$par"
