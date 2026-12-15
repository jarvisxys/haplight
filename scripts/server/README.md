# College server runbook

Run these from WSL (Ubuntu-24.04) on the laptop; they use the WSL SSH key.
The server address goes in `scripts/server/remote.local` as `REMOTE=user@host`
(gitignored, this repository is public).

| Script | What it does |
|---|---|
| `setup.sh` | Creates `/scratch/user6/haplight`, installs uv there, copies the code (`push_code.sh`) and runs `uv sync`. |
| `push_code.sh` | Copies the committed `HEAD` (git archive) to the server repo and records the commit in `REVISION`; refuses while haplight sessions run (`--force` overrides). `--snapshot` copies it to `code/<rev>` instead, never overwritten: start runs there with `CODE=<rev> run.sh ...`, safe while other jobs run. |
| `run.sh NAME CMD...` | Starts `CMD` (at `nice -n 10`, the server is shared) in the repo inside a detached `screen` session `haplight_NAME`, logging to `runs/NAME.log`. |
| `queue.sh JOBFILE N` | Runs on the server (start it with `run.sh`): executes the `NAME<TAB>COMMAND` lines of JOBFILE, N at a time, each logging to `runs/NAME.log`; finished jobs leave `runs/NAME.done` and are skipped on restart. |
| `pull.sh PATH` | Copies `runs/PATH` from the server to `D:\haplight-data\runs\server\PATH`. |
| `cleanup.sh` | Stops every `haplight_*` screen session and deletes `/scratch/user6/haplight`. Pull results first. |

Everything lives under `/scratch/user6/haplight` (`env.sh` points uv, Python, caches and
`TMPDIR` there), so `cleanup.sh` leaves nothing behind. The owner's condition for using the
server is that all of it is deleted when the work is finished.

Server facts (2026-12-15): Ubuntu 24.04, 96 cores, 503 GB RAM, shared by about 25 users,
`screen` only (no tmux, sudo, docker, conda), SLURM down, internet available.
