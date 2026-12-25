#!/bin/bash
source /data/E6_reuse_cpu/planning/env.sh
"$PY" -Bu planning/dev_probe.py
"$PY" -Bu planning/audit.py
"$PY" -Bu planning/size.py
"$PY" -Bu planning/checklist.py
