#!/bin/bash
set -eu
cd /data/E6_reuse_cpu
if ! flock -n run.lock true; then exec bash status.sh; fi
nohup setsid bash RUN_COMMANDS.sh "${1:-all}" </dev/null >>logs/launcher.log 2>&1 &
sleep 1
bash status.sh
