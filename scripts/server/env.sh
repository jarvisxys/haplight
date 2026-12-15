# Sourced on the college server. Everything HAPLight writes lives under $HAPLIGHT_BASE,
# so scripts/server/cleanup.sh can remove all of it with one rm -rf. The server is shared
# and the agreement with its owner is that nothing is left behind after the work is done.
export HAPLIGHT_BASE=/scratch/user6/haplight
export HAPLIGHT_REPO=$HAPLIGHT_BASE/repo
export HAPLIGHT_RUNS=$HAPLIGHT_BASE/runs
# Root of benchmark data (env_profile route dirs are relative to it; RESCO under datasets/).
export HAPLIGHT_DATA=$HAPLIGHT_BASE
export PATH=$HAPLIGHT_BASE/bin:$PATH
# Keep every cache out of $HOME (home disk is 87 % full and must stay clean).
export UV_CACHE_DIR=$HAPLIGHT_BASE/cache/uv
export UV_PYTHON_INSTALL_DIR=$HAPLIGHT_BASE/python
export UV_TOOL_DIR=$HAPLIGHT_BASE/tools
export UV_PROJECT_ENVIRONMENT=$HAPLIGHT_REPO/.venv
export XDG_CACHE_HOME=$HAPLIGHT_BASE/cache
export XDG_DATA_HOME=$HAPLIGHT_BASE/share
export XDG_CONFIG_HOME=$HAPLIGHT_BASE/config
export MPLCONFIGDIR=$HAPLIGHT_BASE/cache/mpl
export TMPDIR=$HAPLIGHT_BASE/tmp
# One thread per SUMO/torch worker; parallelism comes from worker processes.
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
