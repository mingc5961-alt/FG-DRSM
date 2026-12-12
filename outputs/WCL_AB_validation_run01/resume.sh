#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
while pgrep -f '^python -Bu benchmark.py$' >/dev/null; do
    python -B monitor.py >/dev/null
    sleep 20
done
exec bash run.sh
