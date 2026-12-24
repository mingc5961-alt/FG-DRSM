#!/usr/bin/env bash
# Linux run02. Put generated files in a separate directory.
set -eo pipefail
here="$(cd -- "$(dirname -- "$0")" && pwd -P)"
test "$#" -eq 2 || { echo "Usage: bash run_sim.sh RESULT_ROOT smoke|fixed|calibrate|trees|tune|check|test|report|all" >&2; exit 2; }
dest="$(realpath -m -- "$1")"
stage="$2"
: "${FG_HOME:?Set FG_HOME to the existing run03 workspace}"
source "$FG_HOME/restored/env"
set -u
unset PYTHONPATH PYTHONOPTIMIZE
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
export MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
mkdir -p "$dest/logs"
if [ "$stage" = all ]; then
  stages=(smoke fixed calibrate trees tune check test report)
else
  stages=("$stage")
fi
for stage in "${stages[@]}"; do
  case "$stage" in smoke|fixed|calibrate|trees|tune|check|test|report) ;; *) echo "Unknown stage" >&2; exit 2 ;; esac
  "$PY" -Bu "$here/sim.py" "$dest/sim" "$stage" 2>&1 | tee -a "$dest/logs/sim-$stage.log"
done
