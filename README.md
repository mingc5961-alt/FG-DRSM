# WCL 实飞轨迹回放 · AMOVFLY 与 IDF_DS

[实飞结果与统计口径](followups/flight_d81_20261217/README.md) · [八方法结果表](followups/flight_d81_20261217/flight_d81/results/summary_8.csv) · [下载 Excel、逐窗数据与复跑代码](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-flight-d81-20261217)

本分支将冻结的 GRU-81 和 Chronos-81 接入 run02 B5 与 v6 实飞评测。两套协议分别提供合并表与仅新增行的 CSV。B5 的 900 个旧任务全部复现，F 的原始数值保持不变。

---

# WCL run03 · FG-DSRM、GRU 与 Chronos-2 LoRA

[实验说明与六组结果](followups/run03_d81_20261217/README.md) · [中文报告](followups/run03_d81_20261217/study/REPORT.md) · [下载数据与权重](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-run03-d81-20261217)

在 run02 的 192 对世界上完成 2,304 场评测，比较固定观测下的波束指向、有效保持与 EDF 闭环净交付。两个神经模型各使用同一外库的 1,327,104 个训练窗口。F 的 768 场基准逐场核对一致。

---

# run02 新增实验 · Chronos-2、GRU 与 EDF 闭环

[实验设置与复核方法](followups/run02_edf_20261215/README.md) · [八种方法结果表](followups/run02_edf_20261215/C7/results/test_summary.csv) · [下载设置、结果与逐任务记录](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-run02-chronos-gru-edf-20261215)

本分支新增冻结 Chronos-2、GRU 和 LoRA 微调 Chronos-2 的独立 EDF 对照，共 2,944 个正式任务。下方保留原 run02 交接说明。

---

# WCL run02 v2 跨服务器交接

**[从这里恢复并启动新实验](run02/README.md)** · [综合分析报告](delivery/WCL_run02_report.md) · [任务与验收记录](delivery/WCL_run02_progress.txt) · [完整数据 Release](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-ab-validation-run02-v2-20261214)

本版本保留 192 对主验证种子，归档 113,156 项实算及 3,456 项复用记录。新服务器从上方恢复入口开始。下文保留 run01 和 v6 的历史说明。

---

> [WCL A/B 验证实验、结果清单与复现说明](outputs/WCL_AB_validation_run01/README.md) · [数据 Release](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-ab-validation-20261212)

# FG-DRSM · WCL v6 服务器交接包

模型为 `KF-PS-Centered`，使用未平滑的旧 IMM 中心、在线 CV-KF 动态误差底座、平坦时距剖面和双源路线记忆。仓库保留工作区的原始相对路径。代码、计划与轻量表格可直接浏览；大型数组、轨迹和逐笔回执通过 [GitHub 数据 Release](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-v6-server-20261208) 分片分发。

## Linux 服务器还原

使用 Python 3.11 或更高版本。还原脚本使用 Python 标准库，系统安装 curl 时优先用它下载，按分片和原文件逐级核对 SHA-256。请预留约 8 GB 磁盘空间。

```bash
git clone https://github.com/mingc5961-alt/FG-DRSM.git
cd FG-DRSM
git checkout wcl-v6-server-20261208-r1
python3 -B restore_server.py
export AMOVFLY_LOCAL_DIR="$PWD/datasets/multilap_audit"
```

完成时应显示历史冻结清单 `ok=49, bad=0, missing=0`，当前清单 `ok=128, bad=0, missing=0`。中断后重新执行同一条还原命令，可复用已校验的下载分片。代码归档 ZIP 只含 Git 内的内容，仍需执行还原步骤。

## 环境与入口

下面是 CPU 环境及模型加载检查。冻结时的实际库版本见 [runtime.json](outputs/WCL_v6_Freeze_20261208/runtime.json)。AMOVFLY 环境变量需要在读取实飞轨迹的终端中设置。

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install numpy scipy pandas scikit-learn matplotlib
python -B -c "import sys; sys.path.insert(0,'outputs'); from formal_service import load_service; print([(b,load_service(b).policy.tag) for b in (433,849)])"
```

- [正式实验计划与设置](outputs/WCL_FG-DSRM研究计划_20261205/WCL_v6_正式实验计划与设置.md)
- [v6 锁定配置](outputs/WCL_v6_Freeze_20261208/formal_lock_v6.json) · [冻结说明](outputs/WCL_v6_Freeze_20261208/README.md) · [128 项 SHA-256](outputs/WCL_v6_Freeze_20261208/formal_freeze_v6.sha256)
- [阶段 2 五种子验证报告](outputs/WCL_v5_PathB_Stage2_Loop_20261208/REPORT.md) · [正式集开封前修订的 433 笔判据](outputs/WCL_v6_Freeze_20261208/formal_lock_v6.json)
- [逐文件交付清单](server-files.json) · [Release 分片清单](server-assets.json)

## 实飞数据

AMOVFLY 包含逐航次清单对应的 270 份原始遥测、元数据与配对表。IDF_DS 包含 Speedybee 原始归档、8 日双圈登记与评估缓存。实飞部分采用真实位置轨迹和指定阵列几何计算波束指标。公开数据的出处分别见 [AMOVFLY 作者仓库](https://github.com/YujiaoHu/AMOVFLY-Dataset) 和 [IDF_DS 作者归档](https://zenodo.org/records/16992976)。

还原与加载命令仅用于部署验收。正式确认母种子保持封存，正式运行按独立开封指令执行。

