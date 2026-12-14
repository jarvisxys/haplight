#!/usr/bin/env bash
# One-time: uv under /scratch/user6/haplight, code, and the locked environment.
source "$(dirname "$0")/_common.sh"
bash "$ROOT/scripts/server/push_code.sh"
rsh "$ENV && mkdir -p \$UV_CACHE_DIR \$MPLCONFIGDIR \$TMPDIR && \
  { command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=$BASE/bin UV_NO_MODIFY_PATH=1 sh; } && \
  cd $BASE/repo && uv python install 3.12 && uv sync --frozen && \
  uv run python -c 'import sumo, libsumo, torch; print(\"sumo\", libsumo.getVersion(), \"torch\", torch.__version__)'"
