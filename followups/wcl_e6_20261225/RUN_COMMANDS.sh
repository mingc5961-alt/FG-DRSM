#!/bin/bash
set -euo pipefail
source /data/E6_reuse_cpu/env.sh
exec 9>>run.lock
if ! flock -n 9; then bash status.sh; exit 0; fi
echo "$$" >logs/pid
exec >>logs/controller.log 2>&1
note(){ printf '%s %s\n' "$(date -Is)" "$*" | tee -a logs/status; }
trap 'rc=$?; note "controller exit=$rc"; exit "$rc"' EXIT
note "CPU E6 controller $$"
sha256sum -c planning/SHA256SUMS --quiet
for stage in pool validate register fixed flight_e6 cal tune check worlds primary scan final; do
    note "BEGIN $stage"
    ok=0
    for trial in 1 2 3; do
        if E6_TRIAL="$trial" "$PY" -Bu code/launch.py "$stage" >>logs/"$stage".log 2>&1; then ok=1; break; fi
        note "technical failure $stage attempt $trial"
        sleep 4
    done
    if (( ! ok )); then note "STOP $stage see logs/$stage.log"; exit 1; fi
    note "DONE $stage"
    if [[ "${1:-all}" == "$stage" ]]; then exit 0; fi
done
note "ARCHIVED see REPORT_CN.md"
