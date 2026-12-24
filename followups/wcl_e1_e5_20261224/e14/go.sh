#!/usr/bin/env bash
# Linux convenience commands. This driver deliberately has no default launch.
set -euo pipefail
pkg="$(cd -- "$(dirname -- "$0")" && pwd -P)"
: "${FG_HOME:?Set FG_HOME}" "${FG_REPO:?Set FG_REPO}" "${RESULT:?Set RESULT}"
FG_HOME="$(realpath -e -- "$FG_HOME")"
FG_REPO="$(realpath -e -- "$FG_REPO")"
RESULT="$(realpath -m -- "$RESULT")"
export FG_HOME FG_REPO RESULT
export KIT="$FG_REPO/followups/run03_d81_20261217/WCL_run03_192_20261217"
export PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 CUDA_VISIBLE_DEVICES=''
unset PYTHONPATH PYTHONOPTIMIZE
test "$RESULT" != / && test "$RESULT" != "$FG_HOME" || exit 2
for r in "$FG_REPO" "$pkg" "$FG_HOME/restored" "$FG_HOME/src-edf" "$FG_HOME/new" "$FG_HOME/assets"; do
  case "$RESULT/" in "$r/"*) echo "Use a separate RESULT directory" >&2; exit 2;; esac
done
case "${1:-}" in
  static-sim) exec bash "$pkg/preflight.sh" sim ;;
  static-flight) exec bash "$pkg/preflight.sh" flight-cache ;;
  inspect|flight|sim-smoke|fixed|calibrate|trees|tune|check|test|report|sim|bundle) ;;
  *) echo 'Usage: bash go.sh static-sim|static-flight|inspect|flight|sim-smoke|fixed|calibrate|trees|tune|check|test|report|sim|bundle' >&2; exit 2 ;;
esac
mkdir -p "$RESULT/logs"
run_flight() {
  bash "$pkg/e2/run.sh" "$FG_HOME" "$RESULT/e2" "$1" 2>&1 | tee -a "$RESULT/logs/flight-$1.log"
}
case "$1" in
  inspect|flight)
    bash "$pkg/preflight.sh" flight-cache
    run_flight check
    if [[ "$1" == inspect ]]; then exit 0; fi
    if [[ -e "$RESULT/e2/need-network" ]]; then bash "$pkg/preflight.sh" flight; fi
    run_flight build
    test ! -e "$RESULT/e2/need-network"
    run_flight smoke
    run_flight run
    ;;
  bundle)
    python3.12 -I -B "$pkg/collect.py" "$RESULT" ;;
  *)
    bash "$pkg/preflight.sh" sim
    stage="$1"
    case "$stage" in sim-smoke) stage=smoke;; sim) stage=all;; esac
    bash "$pkg/run_sim.sh" "$RESULT" "$stage" ;;
esac
