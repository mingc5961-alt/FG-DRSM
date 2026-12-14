set -e
source /root/rivermind-data/run02/env
cd "$OUT/historic"
exec 9>history.lock
flock -n 9 || exit 1
until grep -q 'Restoring amovfly' "$ROOT/restore.log";do sleep 10;done
$PY -B validate.py
until grep -q 'Verified .* transfer files' "$ROOT/restore.log";do sleep 10;done
$PY -B regression.py >regression.log
$PY -B anchors.py >anchors.log
$PY -B development.py
date -u > verified
