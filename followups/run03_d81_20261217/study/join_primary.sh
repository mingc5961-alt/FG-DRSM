#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/runtime.env"
cd "$NEW"
exec 9>"$NEW/.main-scheduler"
flock -n 9 || exit 11
stamp(){ echo "- $(date -u -Is) $*" | tee -a "$NEW/EXPERIMENT_TRACKER.md"; }
trap 'stamp "主流程未完成，退出位置 $LINENO，核对 logs 后使用相同启动器续跑。"' ERR
launch="$(date -u +%Y%m%dT%H%M%S)"
if [[ ! -f "$NEW/choice_lock.json" ]]; then
    if [[ ${1:-} == "--join" ]]; then
        a=(--join "$2"); b=(--join "$3")
    else
        a=(); b=()
    fi
    bash "$NEW/train_main.sh" C4-81 "${a[@]}" >"logs/C4-81-$launch.log" 2>&1 &
    first=$!
    bash "$NEW/train_main.sh" C7-81 "${b[@]}" >"logs/C7-81-$launch.log" 2>&1 &
    second=$!
    problem=0
    wait "$first" || problem=1
    wait "$second" || problem=1
    test "$problem" -eq 0
fi
cd "$SRC"
if [[ ! -f "$NEW/locks/test_lock.sha256" ]]; then "$CPU" -B main_study.py develop; fi
if [[ ! -f "$NEW/locks/test_complete.json" ]]; then "$CPU" -B main_study.py test; fi
stamp "10、11 正式主对照实算完成，进入逐笔表格汇总和独立复核。"
"$CPU" -B main_study.py tables
"$CPU" -B main_analysis.py
"$CPU" -B main_figures.py
stamp "13 配对统计与绘图完成，14 开始复核冻结状态。"
bash "$NEW/verify_final.sh"
"$CPU" -B main_report.py
stamp "14 报告生成，核验通过，开始打包。"
"$CPU" -B archive_main.py
