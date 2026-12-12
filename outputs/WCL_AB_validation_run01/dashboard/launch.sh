#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"/..
export WCL_WORKERS=40
nohup taskset -c 0-39 bash run.sh >>pipeline.log 2>&1 </dev/null & echo $! >pipeline.pid
wait $!
