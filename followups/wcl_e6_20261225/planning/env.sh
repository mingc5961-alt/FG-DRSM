set -euo pipefail
cd /data/E6_reuse_cpu
export CUDA_VISIBLE_DEVICES="" PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1 BLIS_NUM_THREADS=1
export NPY_DISABLE_CPU_FEATURES=X86_V4 OPENBLAS_CORETYPE=Haswell MKL_ENABLE_INSTRUCTIONS=AVX2 ATEN_CPU_CAPABILITY=avx2 ONEDNN_MAX_CPU_ISA=AVX2
unset PYTHONPATH PYTHONOPTIMIZE
export ROOT=/data/coding/wcl_run03_192/restored FG_ROOT=/data/coding/wcl_run03_192/restored/v6
export A="$ROOT/prev/outputs/WCL_AB_validation_run01" OUT="$ROOT/outputs/WCL_AB_validation_run02_v2" PLAN="$ROOT/WCL_run02_v2"
export PY="$ROOT/venv/bin/python" AMOVFLY_LOCAL_DIR="$FG_ROOT/datasets/multilap_audit"
export TMPDIR="$PWD/planning/tmp" XDG_CACHE_HOME="$PWD/planning/cache" MPLCONFIGDIR="$PWD/planning/cache/mpl"
export JOBLIB_TEMP_FOLDER="$TMPDIR" NUMBA_CACHE_DIR="$XDG_CACHE_HOME/numba"
