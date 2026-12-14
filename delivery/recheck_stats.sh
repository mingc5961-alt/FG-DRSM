#!/bin/bash
set -euo pipefail
source /root/rivermind-data/run02/env
cd "$ROOT/delivery"
recheck=$(mktemp -d "$ROOT/delivery/recheck.XXXXXX")
"$PY" -B "$PLAN/claims.py" "$OUT/locked_plan" "$OUT/evaluation.csv" "$OUT/eligibility.csv" --out "$recheck/inference"
"$PY" -B "$PLAN/tree_effects.py" "$OUT/locked_plan" "$OUT/evaluation.csv" "$OUT/eligibility.csv" "$recheck/tree_effects.csv"
for f in inference/joint.csv inference/atomic.csv tree_effects.csv;do
 cmp "$OUT/$f" "$recheck/$f"
 echo "$f identical"
done
echo "$recheck"
