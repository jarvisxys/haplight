#!/usr/bin/env bash
# queue.sh JOBFILE PARALLEL : runs ON THE SERVER (start it with run.sh). Each JOBFILE line is
# "NAME<TAB>COMMAND"; at most PARALLEL commands run at once, each logging to runs/NAME.log.
# A job already marked done (runs/NAME.done) is skipped, so the queue can be restarted.
set -u
jobfile=$1; par=$2
runs=/scratch/user6/haplight/runs
run_one() {
  name=${1%%$'\t'*}; cmd=${1#*$'\t'}
  [ -f "$runs/$name.done" ] && { echo "skip $name"; return 0; }
  echo "start $name $(date -Is)"
  { echo "start $(date -Is) rev $(cat REVISION)"; nice -n 10 bash -c "$cmd"; rc=$?; echo "exit $rc $(date -Is)"; } > "$runs/$name.log" 2>&1
  rc=$(tail -1 "$runs/$name.log" | awk '{print $2}')
  [ "$rc" = "0" ] && touch "$runs/$name.done"
  echo "end $name rc=$rc $(date -Is)"
}
export -f run_one; export runs
tr -d '\r' < "$jobfile" | grep -v '^\s*$' | tr '\n' '\0' | xargs -0 -P "$par" -I{} bash -c 'run_one "$@"' _ {}
echo "queue finished $(date -Is)"
