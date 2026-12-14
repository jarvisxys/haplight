#!/usr/bin/env bash
# pull.sh PATH : copy runs/PATH from the server to D:\haplight-data\runs\server\PATH.
source "$(dirname "$0")/_common.sh"
dest=/mnt/d/haplight-data/runs/server
mkdir -p "$dest"
rsync -a --info=stats1 "$REMOTE:$BASE/runs/$1" "$dest/"
