#!/usr/bin/env bash
set -eo pipefail
if [ "$#" != 3 ]; then
  echo 'Usage: bash run.sh <run03 FG_HOME> <new output directory> check|build|smoke|run' >&2
  exit 2
fi
entry="$(cd "$(dirname "$0")" && pwd -P)/server.py"
home="$(cd "$1" && pwd -P)"
result="$(realpath -m "$2")"
stage="$3"
if [ -z "$KIT" ] && [ -n "$FG_REPO" ]; then
  export KIT="$FG_REPO/followups/run03_d81_20261217/WCL_run03_192_20261217"
fi
if [ -n "$KIT" ]; then export KIT="$(realpath "$KIT")"; fi
source "$home/new/flight_d81/env.sh"
unset PYTHONOPTIMIZE PYTHONPATH
set -u
test "$home" = "$H" && test -x "$PY" && test -d "$KIT/tools" || {
  echo 'Missing original run03 environment, PY, or KIT/tools' >&2
  exit 2
}
export CUDA_VISIBLE_DEVICES='' PYTHONDONTWRITEBYTECODE=1
mkdir -p "$result"
exec 9>"$result/.lock"
flock -n 9 || { echo 'E2 output already in use' >&2; exit 3; }
case "$stage" in
  check|smoke|run) "$PY" -B "$entry" "$result" "$stage" ;;
  build)
    "$PY" -B "$entry" "$result" build-base
    if [ -e "$result/need-network" ]; then
      test -x "$CPU"
      "$CPU" -B "$entry" "$result" build-neural
    fi
    "$PY" -B "$entry" "$result" check
    ;;
  *) echo 'Unknown stage' >&2; exit 2 ;;
esac
