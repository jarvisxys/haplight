#!/usr/bin/env bash
# run.sh NAME CMD... : run CMD in the server repo inside screen session haplight_NAME.
# With CODE=<rev> in the environment, run in the snapshot $BASE/code/<rev> made by
# push_code.sh --snapshot instead (it is never overwritten, so later pushes cannot disturb
# the run). The venv in $BASE/repo/.venv is shared (env.sh sets UV_PROJECT_ENVIRONMENT).
source "$(dirname "$0")/_common.sh"
name=$1; shift
cmd=$(printf '%q ' "$@")
dir=$BASE/repo
[ -n "${CODE:-}" ] && dir=$BASE/code/$CODE
rsh "test -f $dir/REVISION || { echo 'no code at $dir'; exit 1; }"
rsh "screen -ls | grep -q '\.haplight_$name\b' && { echo 'session haplight_$name already running'; exit 1; }; \
  mkdir -p $BASE/runs && screen -dmS haplight_$name bash -c \"source $dir/scripts/server/env.sh && cd $dir && \
  export SUMO_HOME=\\\$(uv run python -c 'import sumo,os;print(os.path.dirname(sumo.__file__))') && \
  { echo \\\"start \\\$(date -Is) rev \\\$(cat REVISION)\\\"; nice -n 10 $cmd; echo \\\"exit \\\$? \\\$(date -Is)\\\"; } > $BASE/runs/$name.log 2>&1\""
echo "started haplight_$name; log: $BASE/runs/$name.log"
