#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export WCL_WORKERS="${WCL_WORKERS:-8}" AMOVFLY_LOCAL_DIR="$(cd ../.. && pwd)/datasets/multilap_audit"
export PYTHONDONTWRITEBYTECODE=1 PYTHONHASHSEED=0 MPLCONFIGDIR="$PWD/state/mpl"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export PYTHONPATH="$PWD/state/numeric_runtime" CUDA_VISIBLE_DEVICES=""
py="${WCL_PYTHON:-/data/miniconda/envs/torch/bin/python}"
exec "$py" -B e1_finish.py
