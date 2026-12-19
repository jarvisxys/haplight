#!/usr/bin/env bash
# E1 main stage on the server: the 49 training runs, then the 16 evaluations
# (queue.sh has no dependencies). Started by scripts/server/run.sh from the snapshot's root.
#   CODE=<rev> bash scripts/server/run.sh e01m bash experiments/E01_main_comparison/run_main.sh <parallel>
set -u
par=${1:-9}
bash scripts/server/queue.sh experiments/E01_main_comparison/jobs_train.tsv "$par"
bash scripts/server/queue.sh experiments/E01_main_comparison/jobs_eval.tsv "$par"
