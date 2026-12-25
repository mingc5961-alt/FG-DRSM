#!/bin/bash
source /data/E6_reuse_cpu/planning/env.sh
"$PY" -Bu planning/e6_reference.py 2>&1 | tee -a logs/planning_pilot.log
