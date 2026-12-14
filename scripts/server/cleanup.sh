#!/usr/bin/env bash
# Stop every haplight_* screen session and delete everything under /scratch/user6/haplight.
# Pull results first (pull.sh). Agreed condition for using the shared server.
source "$(dirname "$0")/_common.sh"
rsh "for s in \$(screen -ls | grep -o '[0-9]*\.haplight_[A-Za-z0-9_-]*'); do screen -S \$s -X quit; done; \
  rm -rf $BASE && echo 'removed $BASE'; ls /scratch/user6; du -sh ~/.cache/uv ~/.local/share/uv 2>/dev/null || true"
