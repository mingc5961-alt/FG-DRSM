#!/usr/bin/env bash
# Independent GPU trainers and CPU calibration as each model becomes available.
set -euo pipefail
source "$(dirname "$0")/runtime.env"
cd "$SRC"
test -e "$NEW/locks/main_design.json"
arm="$1"
case "$arm" in C4-81|C7-81) ;; *) exit 9 ;; esac
exec 7>"$NEW/.lock-$arm"
flock -n 7 || exit 10
stamp(){ echo "- $(date -u -Is) $*" | tee -a "$NEW/EXPERIMENT_TRACKER.md"; }
trap 'stamp "$arm 当前步骤中断，行 $LINENO。检查 logs 下本臂日志。"' ERR
if [[ ${2:-} == "--join" ]]; then
    pid="$3"
    while [[ ! -e "$NEW/models/$arm/training.json" ]] && kill -0 "$pid" 2>/dev/null; do sleep 4; done
    test -e "$NEW/models/$arm/training.json"
elif [[ ! -e "$NEW/models/$arm/training.json" ]]; then
    if ! "$TRAIN" -B train_scaled.py "$arm"; then
        test "$arm" = C7-81
        test -s "$NEW/models/$arm/resume.pt"
        "$CPU" -B adapter_cpu.py
        "$TRAIN" -B close_c7.py
    fi
fi
stamp "05 $arm 训练完成。07 CPU 内层校准开始。"
if [[ ! -e "$NEW/models/$arm/inner.json" ]]; then "$CPU" -B calibrate.py "$arm"; fi
stamp "07 $arm 校准通过，独立进入 TUNE。"
"$CPU" -B main_study.py tune "$arm"
