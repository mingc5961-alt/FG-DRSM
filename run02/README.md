# 在新服务器上接续 WCL run02 v2

本页对应固定标签 [wcl-ab-validation-run02-v2-20261214](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-ab-validation-run02-v2-20261214)。优先使用本页的迁移入口。[综合报告](../delivery/WCL_run02_report.md) 汇总主实验和追加实验。[完成情况](../delivery/WCL_run02_progress.txt) 按类型列出实算、引用与验收情况。

## 在空目录恢复

使用 Linux、Bash、Git、curl、sha256sum 和带 venv、pip 的 CPython 3.12。原服务器为 3.12.13。需能访问 GitHub、Release 下载地址及 Python 包索引。旧模型使用 joblib，仅从可信仓库及校验通过的文件加载。以下示例把项目和数据放在两个独立目录，可自行修改路径。

```bash
set -e
git clone --depth 1 --single-branch --branch wcl-ab-validation-run02-v2-20261214 https://github.com/mingc5961-alt/FG-DRSM.git FG-run02
cd FG-run02
python3.12 -B run02/restore.py --dest /data/wcl-run02 --profile ready
source /data/wcl-run02/env
```

成功时会看到 `Frozen F OPEN / EDF matched` 和 `Ready`。程序核对主实验锁和追加实验登记文件，加载 EL、0、L、E 四组模型，重放母种子 9624000 的 R16/F OPEN 和 EDF 两项，对比前缀、中心、事件数、有效样本、有效时间和交付量。此次检查只覆盖这两个锚点。完整 64 项跨机复现是 [run02 开始时的历史记录](../outputs/WCL_AB_validation_run02_v2/historic/comparison.json)。

脚本创建独立环境，按 [依赖清单](../outputs/WCL_AB_validation_run02_v2/environment.txt) 安装。已有匹配环境时增加 `--python /path/to/venv/bin/python`，后续恢复使用同一解释器。断网后原命令可重试。脚本跳过通过校验的文件，每份分片解压校验后释放下载缓存。已有文件内容不一致时停止并给出路径，请先保留冲突文件再处理。若下载慢可用 `--jobs 3` 调整并发，范围 1 至 8。已有本地 run02 分片可用 `--mirror /path/to/zips`，这个选项仅替换 run02 分片来源。

| 模式 | 新增下载范围 | 适用情况 |
|---|---|---|
| `--profile quick` | 1 份 TEST 分片，约 41 MB | 验证环境、首对世界和独立新种子 |
| `--profile ready` | 249 份分片，约 10.14 GB | 默认模式，704 个物理世界和 521 份训练及历史文件，适合接着做实验 |
| `--profile full` | 654 份分片，约 29.99 GB | 增加 run02 全部回执、压缩事件和留样，复核两份结果清单 |
| `--profile custom --group test` | 仅所选类别 | 可重复指定 `--group`，不自动运行锚点 |
| `--history` | 按需追加 run01 的 422 个世界及拟合、开发输入 | 复核旧世界和历史数据来源 |
| `--old-receipts` | 按需追加 run01 的 56,222 项回执、事件及留样 | 复核旧回执，恢复时需容纳拼接包和解压文件 |

表中下载量不含 Git、v6 基座和 Python 环境。49 GiB 持久盘建议先用 ready，若全量恢复且叠加两种历史资料，建议预留至少 55 GiB 可用空间。可在同一目标目录从 quick 增补到 ready 或 full。分片组为 `training fit tune check test evaluation development extra`。网络和磁盘允许时才追加历史资料，避免重复下载。以下命令仅校验已有文件，无须下载或仿真。

```bash
python3.12 -B run02/restore.py --dest /data/wcl-run02 --profile ready --check-only
```

## 从已完成的实验启动新实验

在 FG-run02 目录执行。示例沿用 B1 的 F 和 K、R16 和 M8 以及 OPEN 和 EDF。新结果存入 `$ROOT/followups/实验名/`，包括 `inputs.json`、逐任务 JSON、压缩事件和 `summary.csv`。重复相同命令会校验并复用完整回执。若更换脚本、种子、格号、预算或解释器版本，使用另一个实验名。可直接变更并发数，数值库固定单线程。原机 18 核、70 GiB 内存选用 16 个进程，新机先从较低并发开始。

```bash
source /data/wcl-run02/env
"$PY" -B run02/experiment.py --name paired720 --budget 720 \
  --cells R0065 R0066 R0067 R0068 R0081 R0082 R0083 R0084 \
  --seeds 9624000 9624001 --workers 4
cat "$ROOT/followups/paired720/summary.csv"
```

复用的 TEST 母种子范围为 9624000 至 9624191。若要跑完 192 对，将示例的 `--seeds 9624000 9624001` 改为 `--seeds $(seq 9624000 9624191)`，并使用独立名称。用 `--fresh-seeds` 可在新实验目录生成新的物理世界，种子需高于 9624191，请自行检查和其他研究的重合情况。每个新增场景和种子的组合约需 13 MiB。示例展示后台运行和查看日志。

```bash
source /data/wcl-run02/env
nohup "$PY" -Bu run02/experiment.py --name independent01 \
  --cells R0065 R0066 R0067 R0068 --fresh-seeds 9635000 9635001 --workers 2 \
  >> "$ROOT/independent01.log" 2>&1 </dev/null &
tail -n 20 "$ROOT/independent01.log"
```

此入口限 [冻结矩阵](../outputs/WCL_AB_validation_run02_v2/locked_plan/matrix.csv) 的 B1_MAIN。默认预算 849，调整预算仍沿用 849 所选倍率，EDF 使用 run02 留存的 P95。OPEN 没有传输，交付量为零。上述示例仅供探索，复用世界不增加独立样本量。正式提出新主张时另行登记假设、种子、统计协议和验收条件。要比较新硬件，须另开版本，独占单核重新计时并保存新时钟，保留旧时钟与原始冻结文件。

## 资产与验收依据

- [主实验](../outputs/WCL_AB_validation_run02_v2/) 实算 50,564 项，[追加实验](../outputs/WCL_supplement_10h/) 实算 62,592 项，复用 3,456 项。合计实算 113,156 项，逻辑任务 116,612 项。主验证为 192 对。预设联合主张通过 10/12，两场景 R.F-SL 均未通过，见 [joint.csv](../outputs/WCL_AB_validation_run02_v2/inference/joint.csv)。
- [原始交接包](WCL_run02_v2_START.zip) 含 27 个文件。[校验清单](../WCL_run02_v2/SHA256SUMS) 的 SHA-256 为 `3a1cd03f6c6a43ba8db1e20cbe423170212042ab2c68cc4758a1148318bbc432`，共 25 条。原始 [START_RUN02.txt](START_RUN02.txt)、[LIGHT.md](../WCL_run02_v2/LIGHT.md) 和旧机脚本保留历史记录。旧机的 `server_original`、`reproduce`、`launch`、`env` 等含当时的绝对路径，请使用上面的迁移命令。
- [基座提交](https://github.com/mingc5961-alt/FG-DRSM/commit/7442228dea195529ba0b2984bee2bf831d4e8eca) 与 [v6 数据](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-v6-server-20261208) 恢复到 `$ROOT/v6`。[run01 提交](https://github.com/mingc5961-alt/FG-DRSM/commit/c2b314035d20925541c88fa5a8d82be5b858ef05) 与 [历史数据](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-ab-validation-20261212) 分别恢复到 `$ROOT/prev` 和 `$ROOT/run01_data`。上述历史版本及其 Release 是迁移依赖，请保留。
- [核心文件索引](core.json) 覆盖 2,049 份文件。[分片索引](assets.json) 包括 654 个独立 ZIP 和两份报告下载包。[文件校验清单](RELEASE_SHA256SUMS) 覆盖全部 656 项。每个原始文件的路径、大小与校验值保存在 `members.json.gz` 中，run01 的历史输入对应关系和回执校验值见 `old_index.json.gz`。报告下载包可单独阅读或做统计复算，恢复完整实验请使用本页脚本。
- 通过 full 恢复后，主实验和追加实验的 SHA256SUMS 分别验证 103,590 和 125,203 个文件。原始回执在各自的 `shards/版本/格号/` 下。主实验的 `code/world_cache` 保存物理世界，`old_raw` 保存 0/L/E 三组树，`code/fit` 指向 run01 模型，`choices.json` 和 `latency.csv` 保存冻结倍率和时钟。[追加映射](../outputs/WCL_supplement_10h/logical.csv) 可定位引用的原始任务。
