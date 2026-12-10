#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export AMOVFLY_LOCAL_DIR="$(cd ../.. && pwd)/datasets/multilap_audit"
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 MPLCONFIGDIR="$PWD/state/mpl"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
py="${WCL_PYTHON:-/data/miniconda/envs/torch/bin/python}"
if [[ ! -x "$py" && -z "${WCL_PYTHON:-}" ]]; then
    py=python3
fi
export BLIS_NUM_THREADS=1 TORCH_NUM_THREADS=1
WCL_WORKERS="$("$py" -B resources.py workers)"
export WCL_WORKERS
case "${1:-resume}" in
    --check-transfer) exec flock -n state/runner.lock "$py" -B resources.py check-transfer ;;
    --workers) echo "$WCL_WORKERS" ;;
    --follow-current) exec flock state/runner.lock "$py" -B run_expansion.py ;;
    resume) exec flock -n state/runner.lock "$py" -B run_expansion.py ;;
    *) echo "支持 resume、--workers、--check-transfer" >&2; exit 2 ;;
esac
