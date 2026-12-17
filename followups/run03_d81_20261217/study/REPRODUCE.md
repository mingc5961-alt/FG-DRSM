# 结果核对与独立复跑

## 复核公开数据

使用 Python 3.11 或更新版本。在本次实验目录（包含 verify.py 和 study 子目录）执行以下命令，无需 GPU 或模型依赖。

```bash
python3 -B verify.py
```

脚本校验公开文件、原始结果表摘要和 2,304 个唯一任务，重算 36 组预测中心 RMSE 与命中率、12 组 OPEN 或 EDF 有效时间和风险，以及 EDF 净交付与最低单机吞吐。附表 [F 的 768 场对照](results/F_run02_run03.csv) 逐场对齐 run02 的 B1_MAIN 与本次 TEST，OPEN 的吞吐列留空。原始逐世界表见 [run02 per_world.csv](https://github.com/mingc5961-alt/FG-DRSM/blob/ff5b008b57d71e64a7dc3bbb12767b09c749d8ca/outputs/WCL_AB_validation_run02_v2/per_world.csv)。

[本次 Release](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-run03-d81-20261217) 提供独立 HTML、公开主包、权重包和 22 个连续字节分卷。主包包含完整报告、表格、代码及两组模型参数。仅需权重时可单独下载权重包。C7-81 为 LoRA 适配器，底座通过原始固定版本获取。

1. 将公开主包解压到空目录，在包含 verify.py 的位置运行上述核验命令。
2. 如要验证逐场原始文件，将全部 WCL_run03_records.zip.part001 至 part022 下载至同一目录。不要分别解压这些分卷。以下示例将它们存放在 ./parts。
3. 脚本先逐卷校验，再合并为 WCL_run03_records.zip，检查原始 ZIP 的 SHA-256、逐场回执索引与全部 12,288 份记录。若已有完整 ZIP，可以用第二条命令直接检查。

```bash
python3 -B verify.py --parts ./parts
python3 -B verify.py --records ./parts/WCL_run03_records.zip
```

原始 ZIP 的 SHA-256 为 `618c3eb04e3da8d8530770f2d05422f9fbb5c74302ffe50f6114580b73905876`。包内路径以 study/ 开头，可与公开主包解压到同一目录。TEST 中每场各有一份回执、事件流、预测轨迹和审计记录。另含 1,024 场 TUNE 和 CHECK 的三类原始记录。压缩事件使用 Zstandard，预测轨迹为 Zstandard 压缩的 NumPy 数组。

## 从新目录复跑

需要 Linux、Python 3.12.13 及 venv、Git、curl、flock、支持 AVX2 的 CPU 和兼容 PyTorch 2.10.0+cu128 的 NVIDIA GPU。原训练使用 Quadro RTX 6000，评测使用 11 个单线程 CPU 进程。使用新的绝对路径作为 FG_HOME，并确保可以访问 GitHub Release、Hugging Face 和 Python 软件源。建议预留至少 60 GiB 可用磁盘。以下命令会下载输入并重新训练，仅读表时无需运行。

```bash
export KIT="$PWD/WCL_run03_192_20261217"
export FG_HOME="$HOME/wcl_run03_d81_rerun"
bash study/reproduce_primary.sh
```

入口先核验公开工具包，恢复 run02、旧模型与 Chronos-2，要求首种子 8 项一致。之后生成缓存、训练、校准、选择倍率、检查和评测，最后生成表格与报告。请在运行前确认 python3.12 位于 PATH。若底座、依赖或外部归档不可用，先恢复相应的固定版本。跨平台重新训练可能存在浮点差异。

## 公开版与原始签名

报告、科学计算源码、29 份原始顶层 CSV、逐种子索引、两份末轮权重和原始记录沿用完成时的字节。公开版由原运行导出，删除了本机诊断日志、未纳入 TEST 的模型和内部交接材料。执行记录和实验设计使用公开摘要。路径型 JSON 元数据以 $FG_HOME 和 $KIT 代替服务器前缀。末次环境检查使用当前 PATH。

原始 TEST 版本保留在 [test_lock.sha256](locks/test_lock.sha256) 和逐场记录中，用来关联原运行。原始签名覆盖含服务器路径的配置，公开副本使用[独立校验表](../SHA256SUMS)。复跑入口从空目录创建全新的配置、缓存和签名。当前发布核验重算了主要指标，未再次执行完整训练。
