#!/usr/bin/env bash
# Linux, CPython 3.12. Restore and first seed only. No training or new TEST matrix.
set -Eeuo pipefail
umask 027
unset PYTHONPATH PYTHONOPTIMIZE
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
KIT=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
: "${FG_HOME:?Set FG_HOME to an absolute, independent scratch directory first}"
[[ "$FG_HOME" = /* && "$FG_HOME" != "/" ]] || exit 2
mkdir -p "$FG_HOME"
H=$(cd "$FG_HOME" && pwd -P)
[[ "$H" != "$KIT" && "$H" != "$KIT/"* && "$H" != / ]] || exit 2
cd "$H"
for tool in python3.12 curl git sha256sum flock; do command -v "$tool" >/dev/null; done
python3.12 -B -c 'import sys;assert sys.version_info[:2]==(3,12)'
exec 9>"$H/.restore.lock"
flock -n 9 || { echo 'Another process is restoring this study'; exit 2; }
mkdir -p "$H/log" "$H/assets" "$H/new"
exec > >(tee -a "$H/log/bootstrap.log") 2>&1
date -u
df -h "$H"
REPO=https://github.com/mingc5961-alt/FG-DRSM.git
R="$H/src-run02"; S="$H/src-edf"; D="$H/restored"; ASET="$H/assets"; W="$ASET/weights"
E="$S/followups/run02_edf_20261215"
verify(){ printf '%s  %s\n' "$1" "$2" | sha256sum -c -; }
clone_at(){
  if [[ ! -e "$1" ]]; then git -c http.version=HTTP/1.1 clone --depth 1 --single-branch --branch "$2" "$REPO" "$1"; fi
  test "$(git -C "$1" rev-parse HEAD)" = "$3"
  git -C "$1" diff --quiet HEAD --
}
get_blob(){
  if [[ ! -f "$1" ]]; then
    curl --fail --location --retry 5 --retry-delay 3 --output "$1.part" "$2"
    verify "$3" "$1.part"
    mv -n "$1.part" "$1"
  fi
  verify "$3" "$1"
}
clone_at "$R" wcl-ab-validation-run02-v2-20261214 ff5b008b57d71e64a7dc3bbb12767b09c749d8ca
clone_at "$S" wcl-run02-chronos-gru-edf-20261215 b790d25c11bc4e9797830ee32cdcae0ba0dda10a
verify 48fdea6e61579337ceb4e5a4f70b24cbf7432756923161ac23911b7e94a103f1 "$R/run02/restore.py"
python3.12 -B "$KIT/tools/check_run02.py" "$E"
python3.12 -B "$R/run02/restore.py" --dest "$D" --profile quick
python3.12 -B "$R/run02/restore.py" --dest "$D" --profile ready --history
python3.12 -B "$R/run02/restore.py" --dest "$D" --profile ready --history --check-only
source "$D/env"
test "$ROOT" = "$D"
test "$(git -C "$FG_ROOT" rev-parse HEAD)" = 7442228dea195529ba0b2984bee2bf831d4e8eca
test "$(git -C "$ROOT/prev" rev-parse HEAD)" = c2b314035d20925541c88fa5a8d82be5b858ef05
(cd "$FG_ROOT" && "$PY" -B outputs/WCL_v6_Freeze_20261208/verify_freeze.py) | tee "$H/log/freeze_before.txt"
python3.12 -B "$KIT/tools/check_run02.py" "$E" --bank "$FG_ROOT/work/raw180/public_bank/coordinates.npy" \
  --cache "$OUT/code/world_cache" | tee "$H/log/inputs.json"
"$PY" -B "$R/run02/experiment.py" --name run03_F9624000 --cells R0065 R0066 R0081 R0082 \
  --seeds 9624000 --budget 849 --workers 1
Z="$ASET/WCL_run02_C4_C7_weights_v1.zip"
get_blob "$Z" "https://github.com/mingc5961-alt/FG-DRSM/releases/download/wcl-run02-edf-weights-20261215-v1/WCL_run02_C4_C7_weights_v1.zip" \
  8ceabfedf376e698ff9ac0d7ddae7eb45f8bb28d0fee2ddc402957b6f2f7c11b
if [[ ! -e "$W" ]]; then
  python3.12 -B -m zipfile -e "$Z" "$W"
fi
(cd "$W" && sha256sum -c SHA256SUMS.txt && python3.12 -B edf_weights.py verify)
REV=29ec3766d36d6f73f0696f85560a422f50e8498c
B="$ASET/chronos_base.safetensors"
get_blob "$B" "https://huggingface.co/amazon/chronos-2/resolve/$REV/model.safetensors" \
  ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42
for name in C6_C4 C7; do
  target="$W/run02_edf_20261215/$name/models/amazon/chronos-2/$REV/model.safetensors"
  if [[ ! -e "$target" && ! -L "$target" ]]; then ln -s "$B" "$target"; fi
  verify ddcda3c7508bf2528087723e98a20707cc04b7f370ae275a9fd88078ddba4f42 "$target"
done
CPU="$H/cpu/bin/python"
if [[ ! -x "$CPU" ]]; then python3.12 -m venv "$H/cpu"; fi
"$CPU" -m pip install --index-url https://download.pytorch.org/whl/cpu --no-deps 'torch==2.10.0+cpu'
"$CPU" -m pip install -r "$E/C7/audit/packages.txt"
"$CPU" -m pip check
"$CPU" -m pip freeze > "$H/log/cpu_freeze.txt"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
"$CPU" -B "$W/edf_weights.py" smoke --base "$B" --gpu-models "$FG_ROOT/outputs/WCL_v6_Full_Matrix_Expansion_20261209/gpu_models.py"
GATE=$(mktemp -d "$H/new/attempt.XXXXXXXX")
"$CPU" -B "$KIT/tools/replay_anchor.py" --edf "$E" --root-models "$W/run02_edf_20261215" \
  --anchor-f "$D/followups/run03_F9624000" --dest "$GATE/anchor"
"$CPU" -B "$KIT/tools/check_run02.py" "$E" --actual "$GATE/anchor/anchor_actual.csv" | tee "$GATE/check.json"
(cd "$FG_ROOT" && "$PY" -B outputs/WCL_v6_Freeze_20261208/verify_freeze.py) | tee "$GATE/freeze_after.txt"
printf 'Anchor run completed. Inspect %s/anchor/verdict.json and both freeze logs. No training launched.\n' "$GATE"
