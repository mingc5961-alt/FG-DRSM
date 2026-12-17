set -e
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
source "$HERE/../study/runtime.env"
export FLY="$HERE"
export B="$H/src-edf/outputs/WCL_AB_validation_run02_v2"
export PYTHONDONTWRITEBYTECODE=1
cd "$FLY"
