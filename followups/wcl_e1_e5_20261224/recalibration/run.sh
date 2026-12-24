#!/bin/bash
set -eo pipefail
source /data/E4_budget/env.sh
cd /data/E13_recal
exec 8>cache/run.lock
flock -n 8 || exit 2
echo $$ >logs/pid
state(){ echo "$(date -Is) $*" |tee -a logs/status; }
trap 'rc=$?; state "exit=$rc"' EXIT
export E14_WORKERS=4 E14_MIX=0 E14_N=192 E14_FIRST=9760000
for k in smoke calibrate trees tune check test report;do
 state "$k"
 "$PY" -Bu code/sim.py results "$k" >>logs/$k.log 2>&1
done
test "$(wc -l <results/test-joint.csv)" -eq 5
sha256sum results/*.csv results/*.json code/{geometry,sim,tables14}.py >SHA256SUMS.tmp
mv SHA256SUMS.tmp SHA256SUMS
state COMPLETE
