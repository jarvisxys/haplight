#!/usr/bin/env bash
# E1 tuning stage on the server: the 12 training runs, then the 4 validation evaluations
# (queue.sh has no dependencies). Started by scripts/server/run.sh from the snapshot's root.
#   CODE=<rev> bash scripts/server/run.sh e01t bash experiments/E01_main_comparison/run_tune.sh <parallel>
set -u
par=${1:-4}
bash scripts/server/queue.sh experiments/E01_main_comparison/jobs_tune.tsv "$par"
bash scripts/server/queue.sh experiments/E01_main_comparison/jobs_tune_eval.tsv 4
