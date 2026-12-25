# E6 双源轨迹证据与波束有效复用期限

2026 年 12 月 25 日完成。主实验使用 849 次全局付费定位、16 架无人机和 32×32 阵列。比较指标是固定观测下的平均有效复用期限，闭环 EDF 用于复核风险资格。

[中文完整报告](REPORT_CN.md) · [六项主检验](results/main_tests.csv) · [六档全部结果](results/TEST_summary.csv) · [英文论文表格](tables/) · [下载归档](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-e6-20261225)

## 主要结果

7 种方法在 6 档风险上限下共 42 个组合，均通过独立 CHECK 和新 TEST 的 R16、M8 × OPEN、EDF 四格风险检查。主档风险上限为 1.5%。F 的有效复用期限在 R16、M8 分别为 1.505 s 和 1.354 s。

| 主对照 | R16 期限差，ms（95% 配对区间） | M8 期限差，ms（95% 配对区间） |
|---|---:|---:|
| F − SEL，仅保留指向来源 | +218.77 [213.45, 224.00] | +159.46 [155.20, 163.64] |
| F − SHUF，错配未选来源 | +254.47 [249.01, 259.85] | +192.18 [187.79, 196.46] |
| F − WQ，5% 加权经验分位数 | +147.41 [138.05, 156.80] | +258.86 [251.48, 266.30] |

上表使用 192 对独立新母种子。六项预设比较经 Holm 校正后的双侧 p 值均约为 0.00060。各法采用相同风险上限，实际风险有差异。完整方法并非在所有对照中都最长，R16 主档中 DISP 比 F 长 144.76 ms。详见[全部配对结果](results/pairs.csv)。

![各风险上限下的有效复用期限](figures/reuse_cap.png)

[上限与期限的矢量图](figures/reuse_cap.pdf) · [实际 OPEN 风险与期限的矢量图](figures/reuse_R.pdf)

## 完成范围与限制

- [固定参数诊断](results/fixed_pairs.csv)使用历史 192 对母种子和 0.80 倍率。[错配覆盖](results/matching.csv)和五个随机流用于解释机制，重复流不增加样本量。
- [部署比较](results/choices.csv)使用 64 对 TUNE 和 64 对独立 CHECK。六档统一锁定后开启新 TEST。[冻结设计](design.lock.json)及[实验方案](E6_VALIDATION_PLAN_CN.md)记录方法、分组与统计规则。
- [实飞轨迹回放](results/flight_pairs.csv)覆盖 25 日、199 航次，采用 3.4 s 和 6.7 s 观测间隔，按日配对重抽。AMOV 使用 PAST_OTHER_UAV，IDF 使用 SIM_BANK。在 IDF 3.4 s 下，F 相对 SEL 的期限短 475.05 ms，超期风险低 2.189 个百分点。结果来自轨迹驱动回放。
- CQR-SEL、DQ-SEL 缺少可核验的冻结权重，未执行。已有树模型与其他参照保留在[历史结果](results/historical_only.csv)中。全程使用 CPU，未训练模型。此前的 [E1–E5 实验](../wcl_e1_e5_20261224/)单独归档。

## 数据与复现

[代码](code/) · [配置](config/) · [复现说明](REPRODUCE.md) · [主档四格原始统计](results/primary_cells.csv) · [归档验收](archive/verification.json)

本目录保留完成时的原始报告。报告末尾的上传状态对应本地归档时刻。公开下载请使用本次 [GitHub Release](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-e6-20261225)，其中包含 E6_paper.tar.gz、E6_repro.tar.gz 和 SHA256SUMS。逐窗口缓存随复现包提供。完整重放依赖原服务器数据和运行环境，包内不含原始实飞文件、整套旧仓库或大型权重。

在两个压缩包所在目录执行 `sha256sum -c SHA256SUMS`，然后分别解压至不同目录，按各自的 SHA256SUMS 核验内部文件。Git 中本目录下的文件另用 `sha256sum -c FILES.sha256` 校验。
