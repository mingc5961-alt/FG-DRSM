# FG-DSRM 补充实验 E1–E5

**2026 年 12 月 25 日更新**　五种方法的九预算固定观测实验已完成。

[实验完成情况与结论边界](STATUS_CN.md) · [Excel 结果表](E4_deadline.xlsx) · [复用期限主图](E4_deadline/figures/final_main.pdf) · [逐预算报告](E4_deadline/REPORT_CN.md)

基准提交 `272d56198d6597d7172faafcd3a8f345f0b0e4ec`。此目录归档 2026 年 12 月 24 日启动的实验。

| 实验 | 内容 | 入口 |
|---|---|---|
| E1、E3 | 二阶矩与来源消融，固定参数，历史种子 | [固定对照](archive/sim/fixed-pairs.csv) |
| E2 | 25 日、199 航次的轨迹驱动链路回放 | [汇总](archive/e2/summary.csv) |
| E4 | 固定观测下的有效复用期限与风险 | [报告](E4_deadline/REPORT_CN.md) · [消融和实飞](E4_deadline/EVIDENCE_CN.md) · [CPU 吞吐量补充](E4_cpu/results/budget_summary.csv) |
| E5 | 风险与吞吐量权衡 | [中文报告](E5/REPORT_CN.md) · [English](E5/REPORT_EN.md) · [结果](E5/results) · [图](E5/figures) |

[重校准](recalibration/README.md) 另列 E1、E3 的补充性同风险上限实验，见 [联合检验](recalibration/results/test-joint.csv)。原批次仅提供固定参数诊断。原补充包在历史 CAL 的 R16、819970、849 次配置第 16 号索引处未通过匹配检查，后续重校准及旧版 DENSE、MIX 对照未完成。E4 改为固定观测下的有效复用期限研究，按期限重新选点。原 CPU 吞吐量对照单列，取消九预算 GPU 扩展。E5 与新 E4 共用部分数据，不应视为独立重复验证。实飞扫倍率仅作探索性分析。

旧 E4_cpu 的 target=0 表示固定倍率诊断。比较实际吞吐前须检查 qualified、cell_pass 与实际风险上界。空值和未通过风险检查的设置不能计作零吞吐。E5 的显著性检验评价吞吐差异，风险是否合规须另查各项上界。

## 固定参数消融的含义

在 849 次定位预算下，完整方法 F 和 COV、MEAN、SEL、NOE 共享历史 F 的分组校准尺度 q 与部署倍率 α=0.80。E1 改变二阶矩构成，E3 改变参与期限计算的来源。OPEN 保持观测顺序、中心和真实寿命一致，EDF 按各自到期时间闭环调度。实际越期率可以不同，不能由此推断统一 1.5% 风险上限下的最优吞吐排序。固定诊断使用历史 192 对种子，压力检查使用其中前 48 对。

## 文件与复核

从本目录执行 `sha256sum -c SHA256SUMS`。代码保留原服务器路径。复现实验需要相同版本的基础仓库、原始世界、权重和环境。对应目录为 e14 → /data/e14、archive → /data/e14-results/v01、E5 → /data/E5_risk_throughput、E4_cpu → /data/E4_budget、E4_deadline → /data/E4_deadline。E5 的归档脚本和 E4 队列依赖运行时生成的中间文件。复跑请使用独立运行空间。这里未附原始轨迹、模型权重、登录凭据、逐任务缓存和原服务器完整日志。
