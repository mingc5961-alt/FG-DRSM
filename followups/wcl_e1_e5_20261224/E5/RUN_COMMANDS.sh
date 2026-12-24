#!/bin/bash
set -eo pipefail
cd /data/E5_risk_throughput
source env.sh
exec 8>cache/run.lock
flock -n 8 || exit 2
echo $$ >logs/pid
trap 'rc=$?; echo "$(date -Is) exit=$rc" >>logs/status' EXIT
step(){
 local k=$1
 shift
 if test -f logs/$k.ok; then return; fi
 echo "$(date -Is) $k" | tee -a logs/status
 "$PY" "$@" >>logs/$k.log 2>&1
 date -Is >logs/$k.ok
}
step init code/init.py
step regression code/reg.py
step reg code/sim5.py reg
step flight code/flight5.py
step open code/sim5.py open
step edf code/sim5.py edf
step select code/analysis5.py TUNE
step CHECK code/sim5.py CHECK
step verify code/analysis5.py CHECK
step TEST code/sim5.py TEST
step stats code/analysis5.py TEST
step report code/report.py
step pack code/pack.py
