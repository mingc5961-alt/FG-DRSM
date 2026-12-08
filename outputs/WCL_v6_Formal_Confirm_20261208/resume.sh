#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
export MPLBACKEND=Agg MPLCONFIGDIR="$PWD/.mplconfig"
py="${WCL_PYTHON:-/data/chen/server_assessment/venv/bin/python}"
workers="${WCL_WORKERS:-40}"
"$py" -B ../WCL_v6_Freeze_20261208/verify_freeze.py > hash_resume.txt
cmp hash_before.txt hash_resume.txt
"$py" -B screen.py
"$py" -B module1.py "$workers"
"$py" -B subgroups.py "$workers"
"$py" -B inference.py 1
"$py" -B paired_nominal.py
for mode in amov idf regression; do "$py" -B panels.py "$mode" "${WCL_PANEL_WORKERS:-8}"; done
"$py" -B inference.py 3
"$py" -B panels.py sim "${WCL_PANEL_WORKERS:-8}"
"$py" -B inference.py 2
if [[ ! -e runtime_env.json ]]; then "$py" -B latency_bench.py; fi
"$py" -B validate_results.py
"$py" -B ../WCL_v6_Freeze_20261208/verify_freeze.py > hash_after.txt
cmp hash_before.txt hash_after.txt
"$py" -B manuscript.py
