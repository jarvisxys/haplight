#!/usr/bin/env bash
# G02 on the server: training queue, then the two evaluation jobs (queue.sh has no
# dependencies). Started by scripts/server/run.sh from the code snapshot's root.
#   CODE=<rev> bash scripts/server/run.sh g02 bash experiments/G02_fidelity_gate/run_all.sh <parallel>
set -u
par=${1:-7}
bash scripts/server/queue.sh experiments/G02_fidelity_gate/jobs_train.tsv "$par"
bash scripts/server/queue.sh experiments/G02_fidelity_gate/jobs_eval.tsv 2
