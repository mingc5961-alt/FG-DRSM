# WCL run03 · 同一航迹库下的波束预测与网络交付

[完整中文报告](study/REPORT.md) · [六行结果速查](study/results/overview.csv) · [配对差和区间](study/primary_contrasts.csv) · [复现说明](study/REPRODUCE.md) · [下载报告、权重与原始记录](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-run03-d81-20261217)

**在本次 192 对世界中，GRU（C4-81）的 3 秒位置误差最低，两个场景的 EDF 净交付最高。** 相比 FG-DSRM（F），它在 R16 多交付 5.98 Mbps（95% 配对区间 4.44 至 7.48），在 M8 多交付 17.73 Mbps（16.12 至 19.29）。在 M8，GRU 的超期风险也高出 0.210 个百分点。三方案的闭环风险单侧 95% 上界均低于 1.5%。

|场景|方案|3 秒 RMSE（米）|3 dB 命中率|OPEN 有效保持（秒）|EDF 净交付（Mbps）|EDF 超期风险|
|---|---|---:|---:|---:|---:|---:|
|R16|FG-DSRM（F）|10.213|83.381%|1.494|599.375|0.594%|
|R16|GRU（C4-81）|6.365|94.092%|1.433|605.355|0.341%|
|R16|Chronos-2 LoRA（C7-81）|10.689|80.913%|1.130|443.933|0.446%|
|M8|FG-DSRM（F）|11.861|72.668%|1.341|577.424|0.832%|
|M8|GRU（C4-81）|9.443|82.146%|1.358|595.154|1.042%|
|M8|Chronos-2 LoRA（C7-81）|12.129|71.315%|1.045|401.039|0.560%|

![三种方法在两场景下的网络交付、最低单机吞吐与超期风险](study/figures/03_edf.png)

## 对照条件

外库含 16,384 条航迹，两个神经模型各使用每条航迹的 81 个锚点，共 1,327,104 个训练窗口。C4-81 另用 1,008 个开发前缀。F 在线使用双源记忆，神经模型推理时只访问本机付费观测。[训练清单](study/training_manifest.csv)和[校准记录](study/calibration.csv)列出了实际设置。

R16 的 16 架均执行重复任务，M8 有 8 架执行非周期任务。每个世界持续 180 秒，定位 849 次，阵列为 32×32，网络到达负载 650 Mbps。OPEN 在相同的固定观测下比较指向与保持。EDF 由各方法独立调度，沿用其模型系列历史单核 P95 时延，F、C4-81、C7-81 分别为 12.746、3.829、169.145 毫秒。闭环差值包含时延与调度影响。

本次复用 [run02](https://github.com/mingc5961-alt/FG-DRSM/tree/ff5b008b57d71e64a7dc3bbb12767b09c749d8ca/run02) 的 192 对母种子。三种方法、两场景、两模式共 2,304 场。F 的 [768 场逐种子对照](study/results/F_run02_run03.csv) 中，观测历史、预测中心指纹、有效时间、超期数及适用的吞吐指标全部一致。F 只计一次。新增对照沿用原世界，属于补充分析，保留原 Holm 主检验。早期 v6 的 48 种子中心误差另表报告。

## 数据与核验

- [中心精度](study/center_summary.csv) · [保持时间](study/hold_summary.csv) · [闭环交付](study/edf_summary.csv) · [单机账本](study/edf_by_uav.csv)
- [全部 1,410 项配对差](study/contrasts.csv) · [检查与限制](study/failures.csv) · [测试索引](study/results/test_index.csv) · [执行记录](study/EXPERIMENT_TRACKER.md)
- [实验设计](WCL_run03_192_20261217/refine-logs/EXPERIMENT_PLAN.md) · [训练与评测源码](study/src) · [文件校验表](SHA256SUMS)

在本目录执行 `python3 -B verify.py` 可离线核验公开表格。原始回执、事件、预测轨迹和审计文件的合并方法见[复现说明](study/REPRODUCE.md)。
