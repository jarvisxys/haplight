# Sourced by the other server scripts (run them from WSL).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
# shellcheck disable=SC1091
source "$ROOT/scripts/server/remote.local"
: "${REMOTE:?set REMOTE=user@host in scripts/server/remote.local}"
BASE=/scratch/user6/haplight
ENV="source $BASE/repo/scripts/server/env.sh"
rsh() { ssh -o BatchMode=yes -o ConnectTimeout=15 "$REMOTE" "$@"; }
