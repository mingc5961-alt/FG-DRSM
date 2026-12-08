# FG-DRSM · WCL v6 服务器交接包

模型为 `KF-PS-Centered`，使用未平滑的旧 IMM 中心、在线 CV-KF 动态误差底座、平坦时距剖面和双源路线记忆。仓库保留工作区的原始相对路径。代码、计划与轻量表格可直接浏览；大型数组、轨迹和逐笔回执通过 [GitHub 数据 Release](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-v6-server-20261208) 分片分发。

## 本机单核 CPU 延迟（WCL Table V）

在 Intel Core i5-11300H 的逻辑核 7 上，三个入口重放相同的 5,094 笔 EDF 定位（3 个验证种子 × R16/M8 × 849 笔）。每个入口测量三轮，表中分位数按全部 15,282 次更新汇总。

| 入口 | 平均耗时（ms） | P95（ms） | P99（ms） | 超过 20 ms |
|---|---:|---:|---:|---:|
| KF-PS-Centered | 6.33 | 8.98 | 13.96 | 9 笔 |
| Old-PS | 6.51 | 9.84 | 14.65 | 23 笔 |
| KF_plan_width_natural | 5.92 | 9.82 | 14.94 | 33 笔 |

历史 v5 加入冻结 Chronos-2 第四候选后，同机同核的整次更新 P95 为 542.55 ms。该历史值来自 1,056 笔轮询更新，测试时有并发诊断作业。[历史原表](outputs/WCL_v5_PreUnseal_Check_20261208/cpu_latency.csv)

[完整报告与 Table V](outputs/WCL_v6_Local_Latency_20261208/REPORT.md) · [按轮次、场景与组件统计](outputs/WCL_v6_Local_Latency_20261208/summary.csv) · [运行环境](outputs/WCL_v6_Local_Latency_20261208/runtime_env.json) · [逐笔计时与复现脚本](outputs/WCL_v6_Local_Latency_20261208/)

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

