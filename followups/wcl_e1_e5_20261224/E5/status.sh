#!/bin/bash
cd /data/E5_risk_throughput
date -Is
tail -6 logs/status
k=$(tail -1 logs/status|awk '{print $2}')
if [[ "$k" != exit=* ]]; then
 ps -p "$(cat logs/pid)" -o pid,etime,cmd || echo '请检查日志，进程未找到'
 tail -5 "logs/$k.log"
fi
printf 'EDF TUNE 已保存 %s / 44800\n' "$(( $(find cache/edf -name '*.json.sha' | wc -l) * 5 ))"
find . -maxdepth 1 -name '*.zip'
