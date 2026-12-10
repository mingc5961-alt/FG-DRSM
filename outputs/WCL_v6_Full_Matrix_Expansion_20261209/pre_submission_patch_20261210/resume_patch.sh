#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p cache
exec 9>cache/runner.lock
flock -n 9 || exit 1
./patch_env.sh -c "from common_patch import ROOT,verify; verify('resume_before' if (ROOT/'hashes/before.log').exists() else 'before')"
run() {
    local output="$1"
    shift
    if [[ ! -s "$output" ]]; then
        ./patch_env.sh "$@"
    fi
}
run dev_selection_audit.json development.py
run blind_fixed_deployment.csv sim_patch.py blind
run cross_domain_fixed_deployment.csv open_patch.py cross
run zhang_fine_equal_risk.csv open_patch.py zhang
run archived_delay_dual_denominators.csv.gz sim_patch.py original
run m8_fixed_configurations_extended.csv sim_patch.py fine
run real_link_shared_slot.csv real_patch.py
./patch_env.sh close_patch.py
