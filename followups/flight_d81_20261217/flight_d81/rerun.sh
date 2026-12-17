#!/usr/bin/env bash
# Extract the scripts to new/flight_d81 beside the verified new/study directory.
set -eo pipefail
source "$(dirname "$0")/env.sh"
mkdir -p logs results
"$PY" -B baseline.py "${BASE_WORKERS:-8}" | tee logs/base.log
for arm in C4-81 C7-81; do
    "$CPU" -B d81_flights.py "$arm" "${DEEP_WORKERS:-8}" | tee "logs/$arm.log"
done
"$PY" -B summarize.py
"$PY" -B bank_effect.py
"$PY" -B compact.py
"$PY" -B legacy35.py old "${BASE_WORKERS:-8}" | tee logs/v6old.log
"$CPU" -B legacy35.py deep "${DEEP_WORKERS:-8}" | tee logs/v6deep.log
"$PY" -B summarize35.py
