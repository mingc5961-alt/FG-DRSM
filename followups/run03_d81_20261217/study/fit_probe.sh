#!/usr/bin/env bash
set -euo pipefail
cd "$NEW/src"
t="$(date +%s)"
pids=()
for a in C7-A C4-A F K NM; do
  for g in R16 M8; do
    "$CPU" -B fit_probe.py parallel "$a" "$g" > "$NEW/logs/fit-$a-$g.log" 2>&1 &
    pids+=("$!")
  done
done
error=0
for pid in "${pids[@]}";do wait "$pid" || error=1;done
echo "parallel $(( $(date +%s) - t ))s status $error"
test "$error" = 0
for a in C7-A C4-A F; do
  "$CPU" -B fit_probe.py serial "$a" R16 M8
done
