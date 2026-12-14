# 本机复核
保留两个指定提交和同一路径下的 Release 解压结果。先核验 SHA256SUMS，状态和续跑按以下命令执行。

```bash
source /root/rivermind-data/run02/env
cd "$OUT"
sha256sum -c SHA256SUMS
"$ROOT/status"
"$ROOT/start"
```

复算时先在隔离副本保留原始报告。主检验和探索性统计命令如下。

```bash
"$PY" -B "$PLAN/claims.py" "$OUT/locked_plan" evaluation.csv eligibility.csv --out inference_recheck
"$PY" -B "$PLAN/tree_effects.py" "$OUT/locked_plan" evaluation.csv eligibility.csv tree_recheck.csv
```

逐任务分片位于 shards/冻结哈希/配置。JSON 保存签名、世界、计时、评分和校验，zst 解压后为事件数组，npz 为抽样时隙。原数据的发布清单在两个 Git 根及 run01 目录中。摘要包不包含完整数据。
