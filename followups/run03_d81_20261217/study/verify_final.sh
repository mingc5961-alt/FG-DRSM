#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/runtime.env"
cd "$NEW"
(cd "$KIT" && sha256sum -c SHA256SUMS) > logs/check_kit_final.log
for repo in "$H/src-edf" "$H/src-run02" "$ROOT/prev" "$FG_ROOT"; do
  git -C "$repo" diff --quiet HEAD --
  git -C "$repo" rev-parse HEAD
done > logs/check_commits_final.log
cat >logs/commits_expected.txt <<'TXT'
b790d25c11bc4e9797830ee32cdcae0ba0dda10a
ff5b008b57d71e64a7dc3bbb12767b09c749d8ca
c2b314035d20925541c88fa5a8d82be5b858ef05
7442228dea195529ba0b2984bee2bf831d4e8eca
TXT
cmp logs/commits_expected.txt logs/check_commits_final.log
python3.12 -B "$H/src-run02/run02/restore.py" --dest "$ROOT" --profile ready --history --check-only > logs/restore_check_final.log 2>&1
(cd "$FG_ROOT" && "$PY" -B outputs/WCL_v6_Freeze_20261208/verify_freeze.py) | tee freeze_final.txt
cmp freeze_before.txt freeze_final.txt
(cd "$H/assets/weights" && sha256sum -c SHA256SUMS.txt && python3.12 -B edf_weights.py verify) > logs/check_weight_final.log
echo "ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42  $H/assets/chronos_base.safetensors" | sha256sum -c - >> logs/check_weight_final.log
"$CPU" -B "$KIT/tools/check_run02.py" "$E" --cache "$OUT/code/world_cache" --bank "$FG_ROOT/work/raw180/public_bank/coordinates.npy" --actual "$NEW/anchor_actual.csv" >logs/check_inputs_final.json
cd "$SRC"
"$CPU" -B - <<'PY'
from main_study import *
lock,ver=signed_test()
j=plan_main(lock,ver)
idx=[index_row(job,lock,True) for job in j]
verify_subset(idx,j,lock)
table(R/'index_recheck.csv',idx)
histories(idx,R/'regression_recheck.csv')
assert sha(R/'index_recheck.csv')==sha(R/'test_index.csv')
assert sha(R/'regression_recheck.csv')==sha(N/'history_regression.csv')
audit_batch(j,study()['workers'])
assert read(N/'logs/check_inputs_final.json')['fresh_EDF']=='6/6 matched'
for k,h in read(R/'verified.json')['csv'].items():assert sha(k)==h,k
print(v.now(),'Final integrity verification passed',len(idx),'actual subset')
PY
