#!/usr/bin/env bash
# run.sh NAME CMD... : run CMD in the server repo inside screen session haplight_NAME.
source "$(dirname "$0")/_common.sh"
name=$1; shift
cmd=$(printf '%q ' "$@")
rsh "screen -ls | grep -q '\.haplight_$name\b' && { echo 'session haplight_$name already running'; exit 1; }; \
  mkdir -p $BASE/runs && screen -dmS haplight_$name bash -c \"$ENV && cd $BASE/repo && \
  export SUMO_HOME=\\\$(uv run python -c 'import sumo,os;print(os.path.dirname(sumo.__file__))') && \
  { echo \\\"start \\\$(date -Is) rev \\\$(cat REVISION)\\\"; nice -n 10 $cmd; echo \\\"exit \\\$? \\\$(date -Is)\\\"; } > $BASE/runs/$name.log 2>&1\""
echo "started haplight_$name; log: $BASE/runs/$name.log"
