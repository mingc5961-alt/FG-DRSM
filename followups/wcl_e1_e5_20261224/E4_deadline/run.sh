#!/bin/bash
set -eo pipefail
umask 027
source /data/E4_deadline/env.sh
exec 8>cache/queue.lock
flock -n 8 || { echo '复用期限实验已在运行。'; exit 0; }
echo $$ >logs/pid
state(){ echo "$(date -Is) $*" | tee -a logs/status; }
trap 'rc=$?; state "exit=$rc"' EXIT
trap 'state "FAILED line=$LINENO"' ERR
if [[ -s COMPLETE ]]; then sha256sum -c --quiet COMPLETE; exit 0; fi
state VERIFY
(cd "$E4"; sha256sum -c --quiet config/source.sha256)
(cd /data/E13_recal; sha256sum -c --quiet SHA256SUMS)
(cd "$E5"; sha256sum -c --quiet SHA256SUMS)
sha256sum -c --quiet config/analysis.sha256
"$PY" -B code/evidence.py
await_cpu(){
 state "WAIT $1"
 until [[ -s "$E4/logs/$1.ok" ]]; do
  if grep -q "FAILED ${1%%-*} " "$E4/logs/status" || flock -n "$E4/cache/queue.lock" true;then
    if [[ ! -s "$E4/logs/$1.ok" ]];then echo "CPU prerequisite failed or interrupted: $1";return 1;fi
  fi
  sleep 15
 done
}
step(){
 local group=$1 stage=$2
 if [[ ! -s config/$group-$stage.json ]];then
   state "$group $stage"
   "$PY" -B code/analyze.py "$group" "$stage"
 fi
}
step first TUNE
"$PY" -B code/checks.py
if [[ -s logs/initial.pid ]];then
 pid=$(cat logs/initial.pid)
 state "first CHECK (initial)"
 while [[ "$(readlink /proc/$pid/cwd 2>/dev/null || true)" == "$PWD" ]] && ps -p "$pid" -o args= | grep -q "code/analyze.py first CHECK$";do sleep 5;done
fi
step first CHECK
state F_CQR_PRIMARY
"$PY" -B code/preview.py
"$PY" -B code/figures.py preview
await_cpu SL-TEST
step first TEST
state FOUR_METHODS
"$PY" -B code/summary.py partial
"$PY" -B code/figures.py partial
await_cpu K-open
step K TUNE
"$PY" -B code/checks.py
await_cpu K-CHECK
step K CHECK
await_cpu K-TEST
export DEADLINE_WORKERS=20
step K TEST
state VERIFY_COMPLETE
while ! flock -n "$E4/cache/queue.lock" true;do sleep 10;done
test -s "$E4/migration/CPU_READY.json"
grep -q ' CPU_READY_FOR_MIGRATION$' "$E4/logs/status"
tail -1 "$E4/logs/status" | grep -q 'exit=0$'
(cd "$E4"; "$PY" -B migration/checkpoint.py verify)
sha256sum -c --quiet config/analysis.sha256
"$PY" -B code/summary.py final
"$PY" -B code/figures.py final
"$PY" -B code/archive.py
(cd /data/E4_deadline; sha256sum --quiet -c SHA256SUMS)
sha256sum E4_deadline.zip SHA256SUMS > COMPLETE.tmp
mv COMPLETE.tmp COMPLETE
state COMPLETE
