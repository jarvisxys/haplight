#!/usr/bin/env bash
# resume_list.sh JOBFILE > RESUMED.tsv : runs ON THE SERVER before restarting an interrupted
# training queue. Jobs already done (runs/NAME.done) are dropped. A job whose --out folder
# holds a checkpoint (OUT/*/checkpoint.pt) gets "--resume <checkpoint>" appended, so training
# continues from its last saved iteration; its earlier log is kept as runs/NAME.log.partN.
# Other jobs are copied unchanged.
set -u
runs=/scratch/user6/haplight/runs
tr -d '\r' < "$1" | grep -v '^\s*$' | while IFS=$'\t' read -r name cmd; do
  [ -f "$runs/$name.done" ] && continue
  out=$(printf '%s\n' "$cmd" | sed -n 's/.*--out \([^ ]*\).*/\1/p')
  ck=$(ls -d "$out"/*/checkpoint.pt 2>/dev/null | tail -1)
  if [ -f "$runs/$name.log" ]; then
    n=1; while [ -e "$runs/$name.log.part$n" ]; do n=$((n+1)); done
    mv "$runs/$name.log" "$runs/$name.log.part$n"
  fi
  if [ -n "$ck" ]; then printf '%s\t%s --resume %s\n' "$name" "$cmd" "$ck"
  else printf '%s\t%s\n' "$name" "$cmd"; fi
done
