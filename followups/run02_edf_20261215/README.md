# run02 补测 · Chronos-2、GRU 与 EDF 闭环

[八种方法汇总表](C7/results/test_summary.csv) · [逐种子结果](C7/results/test_by_seed.csv) · [C6 与 C4 报告](C6_C4/results/REPORT.md) · [C7 报告](C7/results/REPORT.md) · [下载设置与结果 ZIP](https://github.com/mingc5961-alt/FG-DRSM/releases/download/wcl-run02-chronos-gru-edf-20261215/WCL_run02_EDF_settings_results.zip) · [下载逐任务记录](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-run02-chronos-gru-edf-20261215)

本次在 [run02](https://github.com/mingc5961-alt/FG-DRSM/tree/ff5b008b57d71e64a7dc3bbb12767b09c749d8ca/run02) 基础上增加三个独立预测中心。C7 在看到 C6 的结果后追加。两批实验均按事后系统级对照报告，原 12 项 Holm 主检验保持不变。三种新增方法均通过开发选择和独立 CHECK。

## TEST 结果

下表列出 F 与三种新增方法。每行涵盖 192 个配对母种子，共签发 154,176 条期限。T 为每条可评期限的平均有效秒数，G 为网络净交付。最低单机吞吐先在每个世界取最小值，再对世界求平均。风险上界为单侧 95% 上界。

|场景|方法|T 秒|失效事件数|风险 %|上界 %|G Mbps|最低单机 Mbps|
|---|---|---:|---:|---:|---:|---:|---:|
|R16|F|1.4241|916|0.5941|0.6356|599.375|26.949|
|R16|C4|1.1267|764|0.4955|0.5358|531.258|22.137|
|R16|C6|0.7326|966|0.6266|0.6843|182.145|6.732|
|R16|C7|0.9315|803|0.5208|0.5630|363.652|9.996|
|M8|F|1.2921|1283|0.8322|0.8763|577.424|26.544|
|M8|C4|1.0322|963|0.6246|0.6648|489.729|21.647|
|M8|C6|0.7033|713|0.4625|0.5085|173.409|6.863|
|M8|C7|0.8934|1194|0.7744|0.8205|345.181|11.006|

C7 相对 C6 的 G 在 R16 增加 181.51 Mbps，在 M8 增加 171.77 Mbps。两场景的风险差方向相反。中心、校准、外层倍率与实测时延同时变化，无法把净交付变化单独归因于 LoRA 或期限头。

- [F 减 C6、F 减 C4](C6_C4/results/paired_effects.csv) 和 [C7 减 C6、F 减 C7、C4 减 C7](C7/results/paired_effects.csv) 保留效应量、双侧 95% 区间和退化标记。差值方向为左项减右项，风险差用百分点。
- 完整的八方法表合并 F、K、NM、DQ、CQR 的 1,920 条原 B1 记录和 1,152 条新增 TEST 记录。[引用索引](C7/audit/references.csv) 包括前一批的 C6、C4。两批逐种子表包含相同的引用行，请直接使用八方法表。新增方法逐用户结果见 [C6、C4](C6_C4/results/test_by_uid.csv) 和 [C7](C7/results/test_by_uid.csv)。
- [固定观测序列诊断](C7/audit/open_diagnostic.csv) 比较 TUNE OPEN 上相同倍率时的寿命、T 和风险。当前闭环事件保留中心指纹，未记录逐预测时点的三维坐标，无法直接重算 1、2、3 秒位置 RMSE。[v6 历史 RMSE](history_rmse/WCL_v6_RMSE_sim.csv) 来自[早期固定前缀测试](history_rmse/provenance.json)，其权重和评估样本与本次不同。请单独引用。

## 实验设置

两个场景 R16、M8 均沿用 run02 B1，16 用户，180 秒，849 次付费定位，32×32 阵列，650 Mbps。每世界有 803 条可评期限，尾部 46 次继续计入服务。每个用户使用自身最近 16 次付费观测的时间和位置，坐标独立预测。各服务独立维护 KF、校准和期限，自第一步按自己的已生效期限执行 EDF，无在线检索。期限外层倍率只应用一次，按 20 ms 向下取整，上限 10 秒。

|方法|训练与校准前的设置|冻结倍率|单核 P95 ms|
|---|---|---:|---:|
|C6|冻结的零样本 Chronos-2|0.8|185.690|
|C4|GRU，16,384 条模拟样本及 1,008 个开发前缀，4 轮，学习率 0.0003|0.9|3.829|
|C7|Chronos-2 LoRA，仅 16,384 条模拟样本，秩 8，alpha 16，1 轮，学习率 0.0001|1.0|169.145|

C6 和 C7 共用 amazon/chronos-2 版本 29ec3766d36d6f73f0696f85560a422f50e8498c。原模拟域 C4、C7 权重缺失，两者在 CPU 各训练一次，单独编号为 cpu-retrain-001。两次均用种子 12072026、AdamW、批大小 32。无实飞训练供体。1,440 个去重前缀中保留 432 个独立校准前缀，按模型重算内层校准。C7 未使用其余 1,008 个前缀训练。训练和权重哈希、内层校准见 [C6、C4](C6_C4/models) 和 [C7](C7/models)。[v6 源文件](https://github.com/mingc5961-alt/FG-DRSM/tree/7442228dea195529ba0b2984bee2bf831d4e8eca/outputs/WCL_v6_Full_Matrix_Expansion_20261209) 保留原有训练与预测实现。

### 分组与计数

|批次|TUNE OPEN|TUNE EDF|CHECK|TEST EDF|正式实算|剪枝|
|---|---:|---:|---:|---:|---:|---:|
|[C6、C4 计划](C6_C4/WCL_C6_C4_EDF_v1/plan)|256|512|512|768|2,048|1,792|
|[C7 计划](C7/WCL_C7_EDF_v1/plan)|128|128|256|384|896|1,024|
|合计|384|640|768|1,152|2,944|2,816|

1. TUNE 使用 9623100 至 9623163。OPEN 原始预测按九档倍率复用评分，EDF 按门控逐轮派发。两场景的 OPEN 与 EDF 各自风险需不超过 1.2%。[第一批选择](C6_C4/results/choice_lock.json) 与 [第二批选择](C7/results/choice_lock.json) 在 CHECK 前冻结。
2. CHECK 使用 9623200 至 9623263。每方法四格均需非退化，单侧风险上界不超过 1.5%。详见 [C6、C4 八格](C6_C4/results/check_groups.csv) 和 [C7 四格](C7/results/check_groups.csv)，表中风险以比例表示。
3. TEST 使用 9624000 至 9624191，仅运行 EDF。前 48 对是 192 对的固定前缀。自举以母种子为单位，重抽 10,000 次，种子 20261213，配对比较在同一场景内计算。
4. [第一批验收](C6_C4/results/accepted.json) 与 [第二批验收](C7/results/accepted.json) 均记录零缺失、零无效、零重复和零正式任务失败。锚点、冒烟、计时、训练、引用和重复评分均单列。

### 计时和解释范围

采用 Xeon E5-2696 v4 单核单线程、批大小 1。C6 与 C4 绑定逻辑核 21，C7 绑定逻辑核 38。每方法预热 128 次，随后以 821100 至 821102 的两个场景共六条轨迹做三轮换序，共 15,282 次调用。计时包含 buy 和 choose_pair，排除权重加载。原始纳秒数组见 [C6、C4](C6_C4/results/benchmark) 和 [C7](C7/results/benchmark)。

NEW_P95 使用各自固定 P95 模拟延迟激活。每世界 848 个相邻间隔中，C6 有 730 次在下一次选择之后才生效，C4、C7 为 0。固定 P95 下各方法的服务重叠均为 0。实测逐次时延仍有长尾，详见 [C6、C4 时延分析](C6_C4/audit/clock_sensitivity.csv) 和 [C7 时延分析](C7/audit/clock_sensitivity.csv)。仿真未模拟单核排队，不能据此推断单核实时部署能力。

## 下载和复核

在 [Release](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-run02-chronos-gru-edf-20261215) 下载 WCL_run02_EDF_settings_results.zip，解压后可浏览两份 HTML 报告，或在解压目录运行下列命令。基础核验仅需 Python 3.10 或更新版本，统计复算另需 NumPy。完整核验时把 9 个按方法和阶段划分的 ZIP 保留在解压目录的上一级，无需逐个解压。

~~~bash
cd run02_edf_20261215
python3 -B verify.py
python3 -B verify.py --stats --archives ..
~~~

第一条核验命令检查文件摘要、任务 ID、版本、报告哈希并复跑六轮门控。第二条另外复算计时、CHECK、TEST 及配对区间，逐项核对 2,944 份回执和 2,944 份 Zstandard 压缩事件流。[分包索引](archives.json) 给出任务数、字节数和 SHA-256。全部 ZIP 及 SHA256SUMS.txt 放在同一目录时，可运行下列命令核对下载文件。

~~~bash
sha256sum -c SHA256SUMS.txt
~~~

[适配代码与仿真快照](C6_C4/src) 和 [C7 代码](C7/src) 用于审查实现。完整重跑还需原 run02 数据、v6 依赖、相应模型权重和本地环境。公开包只附训练记录与校准参数，不包含权重、训练样本、原始轨迹、服务器私有配置及内部交接说明。

原始实验锁记录运行时文件的哈希。公开副本在 metadata 中保存去除本机路径、主机标识的环境及来源记录，C7 的输入路径改为环境变量。C6、C4 计划目录的校验表仅列公开文件，原校验表留在 metadata。报告页面删去内部交接细节。公开版本使用本目录的 [SHA256SUMS](SHA256SUMS)，原始验收文件、计时数组、结果表、任务回执和压缩事件均保留原始字节。
