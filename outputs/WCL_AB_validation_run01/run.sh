#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export FG_ROOT="${FG_ROOT:-$(cd ../../source && pwd)}"
export AMOVFLY_LOCAL_DIR="$FG_ROOT/datasets/multilap_audit"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export WCL_WORKERS="${WCL_WORKERS:-40}"
exec 9>pipeline.lock
flock -n 9 || exit 3
test "$(git -C "$FG_ROOT" rev-parse HEAD)" = 7442228dea195529ba0b2984bee2bf831d4e8eca
git -C "$FG_ROOT" diff --exit-code HEAD
python -B "$FG_ROOT/outputs/WCL_v6_Freeze_20261208/verify_freeze.py"
python -B plan/plancheck.py
if ! test -f tasks.csv; then python -B plan/plancheck.py --emit-tasks tasks.csv; fi
if ! test -f fit_lock.json; then
    python -B regression.py >regression.log
    python -B anchors.py >anchors.log
    python -B audit.py >audit.log || test "$(tail -1 audit.log)" = "5438 64 []"
    python -B prelock.py
fi
python -B prelock.py
if ! test -f fit/trees.joblib; then python -Bu development.py fit >fit.log; fi
if ! test -f timing.csv; then python -Bu timing.py >timing.log; fi
if ! test -f day_map.csv; then python -B flight.py; fi
if ! test -f latency.csv; then python -Bu benchmark.py >>benchmark.log; fi
if ! test -f q_components.csv; then python -Bu qcost.py; fi
python -B resource_plan.py
python -B selftest.py
if ! test -f development_probes.csv; then python -Bu validation.py probes >validation.log; fi
python -Bu dashboard/observed.py calibration
python -Bu dashboard/observed.py execute
