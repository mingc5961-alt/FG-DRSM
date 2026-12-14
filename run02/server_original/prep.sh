set -e
source /root/rivermind-data/run02/env
cd "$ROOT"
exec 9>prep.lock
flock -n 9 || exit 1
retry(){
 for delay in 15 60 180 300 600 900; do "$@" && return 0; sleep "$delay"; done; "$@"
}
(retry "$PY" -Bu "$A/release/restore_release.py" fit development receipts world --dest "$ROOT/run01_data" --cache "$ROOT/cache/run01" --jobs 1) > release.log 2>&1 &
p=$!
(cd "$FG_ROOT" && retry "$PY" -Bu restore_server.py --cache-dir "$ROOT/cache/v6" && "$PY" -B outputs/WCL_v6_Freeze_20261208/verify_freeze.py) > restore.log 2>&1 &
q=$!
wait $p; wait $q
