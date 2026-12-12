# 复现和续跑

环境为 Python 3.12.13，安装版本见 environment.txt。当前目录已保存恢复和历史复核证据。以下命令从工作区根目录运行。

```bash
git clone --no-checkout https://github.com/mingc5961-alt/FG-DRSM.git source
git -C source checkout --detach 7442228dea195529ba0b2984bee2bf831d4e8eca
python -B source/restore_server.py --cache-dir "$PWD/cache"
python -B source/outputs/WCL_v6_Freeze_20261208/verify_freeze.py
export FG_ROOT="$PWD/source"
export AMOVFLY_LOCAL_DIR="$FG_ROOT/datasets/multilap_audit"
cd outputs/WCL_AB_validation_run01
python -B regression.py
python -B anchors.py
WCL_WORKERS=40 taskset -c 0-39 bash run.sh >>pipeline.log 2>&1
```

已恢复的工作区只需执行以下命令。保持同一版本的日志、代码与分片，阶段按输入检查通过后推进。新机器端到端延迟要在独立新版本目录重测。

```bash
cd /root/projects/outputs/WCL_AB_validation_run01
WCL_WORKERS=40 taskset -c 0-39 bash run.sh >>pipeline.log 2>&1
```

在当前工作区查看进度。正式结果只在全部分片验证成功后汇总。

```bash
tail -n 10 benchmark.log
tail -n 10 pipeline.log
cat run_manifest.json
```

## 实时计数

服务器的 LIVE.txt 每 5 秒自动更新，记录每个阶段、实验块和方法的状态。下载到本地的副本只保留下载时的状态。执行以下命令查看。

```bash
watch -n 5 -t cat /root/projects/outputs/WCL_AB_validation_run01/LIVE.txt
```

若重启环境，可先执行以下命令恢复进度显示，再用上面的 run.sh 续跑。显示器使用单实例文件锁。

```bash
cd /root/projects/outputs/WCL_AB_validation_run01
nohup python -Bu dashboard/live.py >dashboard/live.log 2>&1 </dev/null & echo $! >dashboard/live.pid
bash dashboard/launch.sh
```

运行标记由 dashboard/observed.py 写入。该脚本只包装作业的开始、完成和失败事件。监视器不读取实验效果。冻结的计算代码保持原哈希。

## 汇总与复核

首次导出时，pandas 把 r.shift 解析成方法，次要配对表键不匹配。仅对这两处索引用 r['shift'] 修正，原始 reporting.py 与 SHA-256 未改动。首次执行的包装器在 versions/first_export，当前 dashboard/observed.py 在重新执行时应用同一修复。若只需复核现有逐世界和逐日文件，在本目录运行以下命令。

```bash
python -B dashboard/recover.py
python -B dashboard/finalize.py
bash inventory.sh
```

dashboard/recover.py 仅导出描述性比较，不重选参数、不改变任何主检验。dashboard/finalize.py 校验冻结清单、任务键、时钟，重建主对照表、实飞表和图。decision.md 是本次运行的人工归纳，重新运行前请另存到新目录。WCL_receipts.zip 包含完整分片目录，可解压到本目录。若使用另一台硬件重新测量，请使用独立空输出目录并复制本目录的程序、protocol.md 和 plan，保留原锁和结果供对照。运行前按仓库 README 恢复数据。工作区的 live.py 只统计状态，最终完成后停止刷新。

本次端到端基准中 F 使用物理核 2，Q 至 NM 使用物理核 1。F 的预热及 3 轮均在修复 Q 导入前完成，该补丁未触及 F 的基准执行路径。源文件、历史锁、失败日志和复测文件均已保留。
