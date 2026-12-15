#!/usr/bin/env bash
# Copy the committed HEAD to the server (uncommitted changes are NOT sent).
#   push_code.sh             -> $BASE/repo (deleted and re-extracted)
#   push_code.sh --force     -> the same, even while haplight sessions run
#   push_code.sh --snapshot  -> $BASE/code/<rev>, a new directory that is never overwritten;
#                               start runs there with CODE=<rev> run.sh ... Safe while jobs run.
source "$(dirname "$0")/_common.sh"
mode=${1:-}
rev=$(git -C "$ROOT" -c safe.directory='*' rev-parse --short HEAD)
dirty=$(git -C "$ROOT" -c safe.directory='*' status --porcelain --untracked-files=no | wc -l)
[ "$dirty" -eq 0 ] || echo "warning: uncommitted changes are not sent (HEAD=$rev)"
if [ "$mode" = "--snapshot" ]; then
  dest=$BASE/code/$rev
  rsh "test ! -e $dest" || { echo "snapshot $dest exists already (immutable)"; exit 1; }
  rsh "mkdir -p $dest $BASE/runs $BASE/tmp"
  git -C "$ROOT" -c safe.directory='*' archive --format=tar HEAD | rsh "tar -x -C $dest"
  rsh "echo $rev > $dest/REVISION"
  echo "snapshot $rev at $BASE/code/$rev (start runs with CODE=$rev)"
  exit 0
fi
# The repo is deleted and re-extracted, so a running job that spawns a worker or reads nets/
# meanwhile can fail. Refuse while any haplight session runs, unless --force (only when the
# code and nets the jobs use are unchanged); --snapshot avoids the problem.
if [ "$mode" != "--force" ]; then
  running=$(rsh "screen -ls | grep -c '\.haplight_'" || true)
  if [ "${running:-0}" != "0" ]; then
    echo "refusing: $running haplight session(s) running (use --snapshot, or --force if their code is unchanged)"; exit 1
  fi
fi
rsh "mkdir -p $BASE/repo $BASE/runs $BASE/bin $BASE/tmp && find $BASE/repo -mindepth 1 -maxdepth 1 ! -name .venv -exec rm -rf {} +"
git -C "$ROOT" -c safe.directory='*' archive --format=tar HEAD | rsh "tar -x -C $BASE/repo"
rsh "echo $rev > $BASE/repo/REVISION"
echo "pushed $rev to $REMOTE:$BASE/repo"
