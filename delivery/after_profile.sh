#!/bin/bash
set -euo pipefail
source /root/rivermind-data/run02/env
cd "$ROOT/delivery"
exec 8> after.lock
flock -n 8
until [ -s components.csv ]; do sleep 5;done
for i in 1 2 3;do
 if "$PY" -Bu replay_audit.py;then exit 0;fi
 sleep 15
done
exit 1
