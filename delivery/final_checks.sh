#!/bin/bash
set -eu
source /root/rivermind-data/run02/env
cd "$ROOT/delivery"
until grep -q 'audit complete' after.log; do sleep 5; done
"$PY" -B source_detail.py
bash recheck_stats.sh >stat_check.log 2>&1
cat stat_check.log
