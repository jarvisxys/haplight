#!/usr/bin/env bash
# Copy the committed HEAD to the server (uncommitted changes are NOT sent).
source "$(dirname "$0")/_common.sh"
rev=$(git -C "$ROOT" -c safe.directory='*' rev-parse --short HEAD)
dirty=$(git -C "$ROOT" -c safe.directory='*' status --porcelain --untracked-files=no | wc -l)
[ "$dirty" -eq 0 ] || echo "warning: uncommitted changes are not sent (HEAD=$rev)"
rsh "mkdir -p $BASE/repo $BASE/runs $BASE/bin $BASE/tmp && find $BASE/repo -mindepth 1 -maxdepth 1 ! -name .venv -exec rm -rf {} +"
git -C "$ROOT" -c safe.directory='*' archive --format=tar HEAD | rsh "tar -x -C $BASE/repo"
rsh "echo $rev > $BASE/repo/REVISION"
echo "pushed $rev to $REMOTE:$BASE/repo"
