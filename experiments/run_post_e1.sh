#!/usr/bin/env bash
# Everything that needs E1's trained checkpoints, in one server session (all preregs tagged):
#   1. E8's perturbed nets (make_jobs.py build);
#   2. one training queue: E5A (15 S2 runs) + E8 (6 dt = 10 s runs);
#   3. one evaluation queue, longest jobs first: E4 (3 x 2,100 episodes), E3 (38), E8 (76),
#      E5A (18), E9 (10).
# Stops before step 3 unless all 49 E1 training runs are marked done. Started by
# scripts/server/run.sh from the snapshot's root:
#   CODE=<rev> bash scripts/server/run.sh post bash experiments/run_post_e1.sh <parallel>
set -u
par=${1:-9}
runs=/scratch/user6/haplight/runs
uv run python experiments/E08_sensitivity/make_jobs.py build $runs/E08/nets || { echo "E8 build failed"; exit 1; }
stamp=$(date +%Y%m%d%H%M)
train=$runs/post_train_$stamp.tsv
evals=$runs/post_eval_$stamp.tsv
cat experiments/E05_ablations/jobs_train.tsv experiments/E08_sensitivity/jobs_train.tsv > "$train"
cat experiments/E04_deadlock_power/jobs.tsv experiments/E03_robustness/jobs.tsv \
    experiments/E08_sensitivity/jobs_eval.tsv experiments/E05_ablations/jobs_eval.tsv \
    experiments/E09_generalisation/jobs.tsv > "$evals"
bash scripts/server/queue.sh "$train" "$par"
missing=0
for name in $(cut -f1 experiments/E01_main_comparison/jobs_train.tsv | tr -d '\r'); do
  [ -f "$runs/$name.done" ] || { echo "E1 not done: $name"; missing=$((missing+1)); }
done
[ "$missing" -eq 0 ] || { echo "stopping before the evaluations: $missing E1 training runs not done"; exit 1; }
bash scripts/server/queue.sh "$evals" "$par"
