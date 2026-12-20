#!/usr/bin/env bash
# Restart of E1's main stage after an interruption: finished training runs are skipped,
# interrupted ones continue from their checkpoint (scripts/server/resume_list.sh), then the
# 16 evaluations run. Started by scripts/server/run.sh from the snapshot's root:
#   CODE=<rev> bash scripts/server/run.sh e01m2 bash experiments/E01_main_comparison/run_main_resume.sh <parallel>
set -u
par=${1:-9}
list=/scratch/user6/haplight/runs/e01m_resume_$(date +%Y%m%d%H%M).tsv
bash scripts/server/resume_list.sh experiments/E01_main_comparison/jobs_train.tsv > "$list"
echo "resume list: $list ($(wc -l < "$list") jobs, $(grep -c -- '--resume' "$list") resumed)"
bash scripts/server/queue.sh "$list" "$par"
bash scripts/server/queue.sh experiments/E01_main_comparison/jobs_eval.tsv "$par"
