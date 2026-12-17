# WCL 实飞轨迹对照 · FG-DSRM、GRU 与 Chronos-2 LoRA

[Excel 工作簿](https://github.com/mingc5961-alt/FG-DRSM/releases/download/wcl-flight-d81-20261217/Flight_comparison.xlsx) · [实验包](https://github.com/mingc5961-alt/FG-DRSM/releases/download/wcl-flight-d81-20261217/WCL_real_flight_comparison.zip) · [发布附件与校验值](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-flight-d81-20261217) · [复跑方法与指标定义](flight_d81/README.md)

在 AMOVFLY 的 181 个航次（17 日）和 IDF_DS 的 18 条日志（8 日）上，将 [run03 模型](../run03_d81_20261217/README.md)接入两套历史评测协议。C4-81 为 GRU，C7-81 为 Chronos-2 LoRA。二者沿用冻结权重与校准，不使用实飞数据重新训练或调参，推理时只读取本机已付费的历史观测。

## B5 固定观测

AMOVFLY 采用过去日跨机库，IDF_DS 采用模拟航迹库。表中定位间隔为相邻定位的时间差，预测时距均为 3 秒。T 为有效保持时间，R 为签发期限超过几何寿命的比例。

| 数据集 | 间隔（秒） | 方法 | RMSE（米） | 夹角（°） | 3 dB 命中率 | T（秒） | R | 风险单侧 95% 上界 |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| AMOVFLY | 3.4 | F | 8.501 | 1.941 | 67.36% | 0.543 | 0.199% | 0.347% |
| AMOVFLY | 3.4 | C4-81 | 10.202 | 2.755 | 46.04% | 0.457 | 0.177% | 0.313% |
| AMOVFLY | 3.4 | C7-81 | 9.032 | 2.313 | 54.35% | 0.379 | 0.011% | 0.022% |
| IDF_DS | 3.4 | F | 17.819 | 1.335 | 87.89% | 1.940 | 0.637% | 0.721% |
| IDF_DS | 3.4 | C4-81 | 29.799 | 3.604 | 66.34% | 1.644 | 0.234% | 0.299% |
| IDF_DS | 3.4 | C7-81 | 23.586 | 2.631 | 78.60% | 1.382 | 0.106% | 0.165% |
| AMOVFLY | 6.7 | F | 11.503 | 2.851 | 51.98% | 0.227 | 0.000% | 零事件，未定 |
| AMOVFLY | 6.7 | C4-81 | 11.417 | 3.098 | 44.09% | 0.399 | 0.106% | 0.182% |
| AMOVFLY | 6.7 | C7-81 | 10.440 | 2.601 | 48.39% | 0.382 | 0.191% | 0.361% |
| IDF_DS | 6.7 | F | 23.884 | 1.706 | 83.24% | 1.087 | 0.084% | 0.167% |
| IDF_DS | 6.7 | C4-81 | 30.954 | 3.685 | 64.90% | 1.539 | 0.125% | 0.211% |
| IDF_DS | 6.7 | C7-81 | 23.655 | 2.667 | 80.86% | 1.427 | 0.376% | 0.625% |

在 3.4 秒间隔下，F 在这两组对照中的位置 RMSE 更小、命中率更高、T 更长，超期率也更高。间隔延长到 6.7 秒后，F 的 T 低于两种神经模型。IDF_DS 换用过去日库时，F 在 3.4 秒下的 R 为 1.551%，上界为 1.900%，超过 1.5% 参考线。

[八方法对比](flight_d81/results/summary_8.csv) · [按日配对差与区间](flight_d81/results/paired_F_minus_other.csv) · [F 换库比较](flight_d81/results/paired_F_banks.csv) · [分段结果](flight_d81/results/lap.csv)

## 历史表与新增结果

| 原表 | 合并后的实飞表 | 仅新增行 | 对照口径 |
|---|---|---|---|
| run02 B5 | [cells](flight_d81/results/cells_B5_merged.csv) | [24 行](flight_d81/results/cells_B5_append.csv) | 3.4 和 6.7 秒，按评分窗或链路时长加权 |
| v6 中心 | [center](flight_d81/results/v6_center_merged.csv) | [450 行](flight_d81/results/v6_center_append.csv) | 3.5 秒，逐航次计算，按日等权，基准 C0 |
| v6 期限 | [open_nominal](flight_d81/results/v6_open_nominal_merged.csv) | [250 行](flight_d81/results/v6_open_nominal_append.csv) | 3.5 秒，逐航次计算，按日等权，基准 T0 |

旧表数值原样保留。两套协议分表报告。神经模型的预测在各对照库下复用，统计时须去重。无线部分使用实飞轨迹驱动单链路仿真。多用户 EDF 结果见 [run03 仿真报告](../run03_d81_20261217/study/REPORT.md)。

## 核验

B5 的 [900 个按日任务](flight_d81/results/regression_900.csv)全部复跑，压缩事件的 SHA-256 和逐航次记录均与存档一致。[216 行绝对指标与 180 行配对结果](flight_d81/results/old_stats_regression.csv)的最大数值差为 0。v6 的 [778 个航次与库组合](flight_d81/results/v6_old_check.csv)重算了 C0、C1、C2、C10、C11 和 T0。其他旧方法保留存档结果。

在本目录运行 `python3 -B flight_d81/verify.py` 可用标准库核对文件、逐窗评分和新增均值。完整重跑还需原项目的实飞数据、模型和还原环境，依赖清单见[说明](flight_d81/README.md)和[哈希记录](flight_d81/manifest.json)。
