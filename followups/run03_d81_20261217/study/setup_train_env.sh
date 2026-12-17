#!/usr/bin/env bash
set -euo pipefail
umask 027
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 PIP_NO_CACHE_DIR=1
unset PYTHONPATH
install="$FG_HOME/train"
new="$FG_HOME/new/study"
cpu="$FG_HOME/cpu/bin/python"
"$cpu" -B -m pip check
python3.12 -m venv "$install"
target="$install/lib/python3.12/site-packages"
src="$(python3.12 -c 'import sysconfig;print(sysconfig.get_path("purelib"))')"
spec="$FG_HOME/src-edf/followups/run02_edf_20261215/C7/audit/packages.txt"
sed 's/^torch==2.10.0+cpu$/torch==2.10.0+cu128/' "$spec" > "$new/train-requirements.txt"
if [[ -d "$src/torch-2.10.0+cu128.dist-info" ]]; then
  # Reuse existing CUDA binaries via symlinks. Never pip-upgrade or write to these shared paths.
  for p in "$src"/{torch,torchgen,functorch,torch-2.10.0+cu128.dist-info,cuda,cuda_*.dist-info,triton,triton-*.dist-info,nvidia,nvidia_*_cu12-*.dist-info}; do
    test -d "$p"
    if [[ ! -e "$target/${p##*/}" ]]; then ln -s "$p" "$target/"; fi
    test "$p" -ef "$target/${p##*/}"
  done
else
  "$install/bin/python" -m pip install --index-url https://download.pytorch.org/whl/cu128 'torch==2.10.0+cu128'
fi
"$install/bin/python" -m pip install -r "$new/train-requirements.txt"
"$install/bin/python" -m pip check
"$install/bin/python" -m pip freeze > "$new/train_freeze.txt"
"$install/bin/python" -B - <<'PY'
import torch, chronos, transformers, peft, numpy, sys, os
print(sys.version,torch.__version__,torch.version.cuda, torch.cuda.get_device_properties(0), flush=True)
assert torch.__version__=='2.10.0+cu128' and torch.cuda.is_available()
print('GPU environment ready. No training.')
PY
