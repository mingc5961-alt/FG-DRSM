set -e
source /root/rivermind-data/run02/env
cd "$OUT/old"
exec 9> correction.lock
flock -n 9 || exit 1
until grep -q 'all old prefixes OK' "$ROOT/prefix.log"; do sleep 15;done
"$PY" -Bu correct.py
