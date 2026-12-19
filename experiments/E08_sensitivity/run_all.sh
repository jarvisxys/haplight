#!/usr/bin/env bash
# E8 on the server: build the perturbed nets, then the dt = 10 s training runs, then every
# evaluation (queue.sh has no dependencies). Started by scripts/server/run.sh from the
# snapshot's root, after make_jobs.py has written jobs_*.tsv:
#   CODE=<rev> bash scripts/server/run.sh e08 bash experiments/E08_sensitivity/run_all.sh <parallel>
set -eu
par=${1:-4}
uv run python experiments/E08_sensitivity/make_jobs.py build /scratch/user6/haplight/runs/E08/nets
set +e
bash scripts/server/queue.sh experiments/E08_sensitivity/jobs_train.tsv "$par"
bash scripts/server/queue.sh experiments/E08_sensitivity/jobs_eval.tsv "$par"
