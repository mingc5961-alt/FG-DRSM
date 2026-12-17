#!/usr/bin/env bash
# Fresh workspace only. This launcher does not import scientific results or locks from another evaluation.
set -euo pipefail
umask 027
base="$(cd -- "$(dirname "$0")" && pwd -P)"
: "${FG_HOME:?Supply a new, unused absolute FG_HOME for the independent rerun}"
[[ "$FG_HOME" = /* && "$FG_HOME" != "/" && ! -e "$FG_HOME" ]]
export KIT="${KIT:-$(dirname "$base")/WCL_run03_192_20261217}"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 PIP_NO_CACHE_DIR=1
unset PYTHONPATH PYTHONOPTIMIZE
(cd "$KIT" && sha256sum -c SHA256SUMS)
export NEW="$FG_HOME/new/study"
mkdir -p "$FG_HOME"/{log,restored} "$NEW"/{results,models,locks,logs,cache,staging,figures}
cp -r "$base/src" "$NEW/"
cp "$base"/*.py "$base"/*.sh "$base"/*.env "$base"/{ETA_MAIN.md,REPRODUCE.md} "$NEW/"
cp "$base/locks/main_design.json" "$NEW/locks/"
cp "$KIT/refine-logs/EXPERIMENT_TRACKER.md" "$NEW/EXPERIMENT_TRACKER.md"
echo "- $(date -u -Is) 重新实算缩减的三方案子集。历史范围变更和数值诊断详见首次发布包。" >> "$NEW/EXPERIMENT_TRACKER.md"
source "$NEW/cpu_e5.env"
python3.12 -m venv "$FG_HOME/restored/venv"
python3.12 -m venv "$FG_HOME/cpu"
bash "$KIT/tools/restore_and_gate.sh" > "$FG_HOME/log/gate-02.log" 2>&1
source "$NEW/runtime.env"
"$PY" -B "$NEW/check_worlds.py"
"$CPU" -B "$NEW/verify_anchor.py" "$FG_HOME"/new/attempt.*
mkdir -p "$NEW/logs/restore"
cp -r "$FG_HOME"/new/attempt.* "$NEW/logs/restore/"
cp "$FG_HOME/log/"{gate-02.log,cpu_freeze.txt} "$NEW/logs/restore/"
bash "$NEW/setup_train_env.sh"
cd "$SRC"
"$CPU" -B "$KIT/tools/donor_windows.py"
"$TRAIN" -B prepare_data.py d1
"$CPU" -B prepare_data.py overlap
"$CPU" -B scoring.py
"$TRAIN" -B train_scaled.py --probe
bash "$NEW/fit_probe.sh"
"$CPU" -B fit_load.py
"$CPU" -B fit_concurrency.py
"$CPU" -B estimate.py
"$CPU" -B test_stats.py
"$TRAIN" -B prepare_data.py build
cd "$NEW"
exec bash ./join_primary.sh > logs/pipeline-fresh.log 2>&1
