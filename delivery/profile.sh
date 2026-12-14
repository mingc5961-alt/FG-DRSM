#!/bin/bash
set -euo pipefail
source /root/rivermind-data/run02/env
cd "$ROOT/delivery"
exec 9> profile.lock
flock -n 9
until test -e "$ROOT/verify_end.txt" && [ "$(wc -l < "$ROOT/verify_end.txt")" -ge 2 ]; do sleep 3;done
test "$(grep -c '^0 ' "$ROOT/verify_end.txt")" -eq 2
for cool in 20 60 180; do
 if "$PY" -Bu split.py; then exit 0;fi
 sleep "$cool"
done
exit 1
