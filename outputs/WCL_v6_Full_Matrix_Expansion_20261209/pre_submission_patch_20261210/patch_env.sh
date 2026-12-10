#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export CUDA_VISIBLE_DEVICES="" PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
export MPLCONFIGDIR="$PWD/cache/mpl" AMOVFLY_LOCAL_DIR="$(cd ../../.. && pwd)/datasets/multilap_audit"
export PYTHONPATH="$PWD/../state/numeric_runtime:$PWD/.."
exec "${WCL_PYTHON:-/data/miniconda/envs/torch/bin/python}" -B "$@"
