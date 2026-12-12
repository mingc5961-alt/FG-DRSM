# WCL A/B 验证 · run01

正式矩阵覆盖 14 类实验、1,140 个配置，共完成 56,222 个任务。逐世界 53,664 条，逐日 2,558 条。实飞数据用于模型回放。实验设计、调参、历史复核和正式结果均按本次运行归档。

| 用途 | 文件 |
| --- | --- |
| 结论及限制 | [结论](decision.md) · [主要比较](main_comparisons.csv) · [验收](acceptance.json) |
| 实验范围 | [原计划](plan/PLAN.md) · [分类清单](experiment_inventory.md) · [执行状态快照](LIVE.txt) · [任务表](tasks.csv) |
| 审计 | [历史锚点](historical_anchors.csv) · [预注册](preregister.completed.json) · [冻结清单](freeze.json) · [计时](timing.csv) |
| 结果 | [逐世界](per_world.csv.gz) · [逐日](per_day.csv.gz) · [逐航班](per_flight.csv.gz) · [逐机](per_aircraft.csv.gz) · [配置汇总](all_cells.csv) |
| 复现 | [原服务器命令及导出修正说明](repro.md) · [环境](environment.txt) · [Release 文件清单](release-assets.json) · [Git 文件校验](SHA256SUMS) |

## 读取归档

使用 Python 3.11 或更高版本和 curl。只读表格无需恢复数据。在新目录执行以下命令。

```bash
git clone --single-branch -b results/wcl-ab-validation-20261212 https://github.com/mingc5961-alt/FG-DRSM.git validation
cd validation/outputs/WCL_AB_validation_run01
sha256sum -c SHA256SUMS
python3 -B release/restore_release.py receipts
```

[数据 Release](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-ab-validation-20261212) 提供逐笔回执与时隙表（receipts）、拟合数据（fit）、调参及校准分片（development）、世界缓存（world）和原交付包（run）。可组合选择或使用 all。分片按 SHA-256 验证，原交付包解压至 .release-cache/original_delivery。已存在且内容不同的文件会中止解压。加 --verify-only 可只下载和校验。全量恢复建议为下载缓存、合并包和解压结果预留 45 GB 以上空间，历史数据另计。

## 复核与续跑

从上述实验目录执行以下命令。历史源码与本次结果分开存放，以满足程序对历史提交的检查。先按 environment.txt 配置实验环境。复核脚本会重新写入汇总文件，建议在独立副本中执行。

```bash
git worktree add --detach ../../../source 7442228dea195529ba0b2984bee2bf831d4e8eca
export FG_ROOT="$(cd ../../../source && pwd)"
export AMOVFLY_LOCAL_DIR="$FG_ROOT/datasets/multilap_audit"
(cd "$FG_ROOT" && python3 -B restore_server.py && python3 -B outputs/WCL_v6_Freeze_20261208/verify_freeze.py)
python3 -B dashboard/recover.py
python3 -B dashboard/finalize.py
```

若要续跑同版本任务，保留上述环境变量，在实验副本内恢复回执及缓存。恢复脚本会自动创建监控所需的空目录。

```bash
python3 -B release/restore_release.py receipts fit development world
WCL_WORKERS=40 bash run.sh
```

新机器重新计时或调参应另建运行目录，保留原冻结记录。GitHub 上的 LIVE.txt 为完成时快照。归档不包含原进程的 PID 文件和运行锁。
