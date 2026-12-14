FG-DSRM · WCL run02 v2　交付说明

请先打开 WCL_run02_report.html。它内嵌两幅图，无须联网。Markdown 版与两幅 PNG 要放在同一个目录。WCL_run02_progress.txt 为结束时的任务、资源及分类快照。

一、下载包
WCL_run02_summary.zip 含综合报告、进度、核心统计、开盲前补测登记、冻结标识、诊断与复核结果。
WCL_run02_reproduction.zip 另含统计复算输入、逐世界及逐日表、原计划逐机和逐航次表、补测逐键表、计时原始样本、门控证据、代码、差异、冻结模型与文件哈希清单。两包为各自完整的 ZIP，可任选其一。完整物理世界、历史工程、回执及压缩事件保存在服务器，未将这些大文件在盘上再复制一份。
包内最外层 SHA256SUMS 只校验该下载包的文件。复现包 primary/SHA256SUMS 与 supplement/SHA256SUMS 覆盖服务器完整结果树，需要在对应服务器目录复核。

二、阅读顺序
primary/inference/joint.csv 为预设判决，atomic.csv 为分项参数。atomic.csv 的风险是比例，其他报告表 risk_pp 以百分数计，风险差为百分点。cells.csv 和 exploratory.csv 的区间未做多重调整，uncertain=1 的数字仅供描述。
primary/tree_effects.csv 为原 48 对探索性树对照。supplement/summary.csv、pairs.csv、tree.csv、schedule.csv 中选 sample=ALL192 看扩展的 192 对。NEST48 和 TAIL144 划分这 192 对。使用 cell 连接 supplement/matrix.csv 取预算、库、孔径等条件，原 B1 用 primary/locked_plan/matrix.csv。pairs.csv 的 reference 和 alternative 为相减的两个格号。B3 孔径比较尤其需要按格号加入孔径字段。
deployment.csv 已合并 192 对 EDF 的实验条件。event_diagnostics.csv 以 total 为定位分母、eligible 为有完整随访的分母，比例列如 donor_avail 使用 0 到 1，risk_pct 为 0 到 100。每行的 n 为原格母种子或日期数。组别 all 与细分组有重叠。lap 是日志加载器的轨迹段索引。结果中无可比复访段时不推断复访收益。fork_first.csv 的空值表示在可评分窗中未观察到期限超越真实寿命。额外的 donor_agreement.csv、aperture_samples.csv 是只读重放统计，不增加冻结样本。
primary/benchmark/ 是正式 P95 的原始输入索引和分轮样本。timings/ 是分段诊断，npy 列依次为滤波、付费中心与检索、期限头、孔径选择、总时间（均为纳秒）和两维孔径大小，行与 primary/benchmark/inputs.json 对齐。后者不会替换部署时钟。
若自动摘要 REPORT.md 与综合报告的样本规模不同，请先核对实验阶段。primary 只写原计划，supplement 包含追加分析。原计划的 B2、B3 非交叉部分及 B4 仍保留原 48 对。

三、服务器核验
以下在 Bash 运行。两个 SHA256SUMS 扫描大文件需要数分钟。
source /root/rivermind-data/run02/env
S="$ROOT/outputs/WCL_supplement_10h"
cat "$ROOT/LIVE.txt"
git -C "$FG_ROOT" rev-parse HEAD
git -C "$ROOT/prev" rev-parse HEAD
(cd "$PLAN" && sha256sum SHA256SUMS && sha256sum -c --quiet SHA256SUMS)
(cd "$OUT" && sha256sum -c --quiet SHA256SUMS)
(cd "$S" && sha256sum -c --quiet SHA256SUMS)
bash "$ROOT/delivery/recheck_stats.sh"

复算脚本在 delivery/recheck.* 新目录写出结果并逐字节比较，不覆盖冻结文件。在另一台机器只复算主张时，从复现包解压目录执行下列命令。使用 Python 3.12，依赖版本参见 primary/environment.txt。
python3 -B primary/reproduce/WCL_run02_v2/claims.py primary/locked_plan primary/evaluation.csv primary/eligibility.csv --out stats_new
python3 -B primary/reproduce/WCL_run02_v2/tree_effects.py primary/locked_plan primary/evaluation.csv primary/eligibility.csv tree_new.csv
cmp stats_new/joint.csv primary/inference/joint.csv
cmp stats_new/atomic.csv primary/inference/atomic.csv
cmp tree_new.csv primary/tree_effects.csv

四、原始资产和恢复
服务器持久根目录为 /root/rivermind-data/run02。完整基座、run01 Git 根、按需恢复的旧资产分别为 v6、prev、run01_data。仓库 https://github.com/mingc5961-alt/FG-DRSM.git 。补齐新环境需先还原两个指定提交和 Release，使用 primary/reproduce/START_RUN02.txt 中的步骤与 primary/reproduce/WCL_run02_v2 对应版本。基座 Release 为 wcl-v6-server-20261208，run01 为 wcl-ab-validation-20261212。旧校验数据使用旧计时，重新测量主计划部署时延会形成不同的硬件版本。摘要与复现包均不含完整 Git 仓库或全部 Release。
当前服务器保留了原项目绝对路径和原始签名。主任务中断恢复用 "$ROOT/start"，补测中断恢复用 "$S/launch"，状态查看用 "$ROOT/status" 和 cat "$ROOT/LIVE.txt"。当前已全部完成，正常核验无需启动调度器。若需继续分段诊断可用 "$ROOT/delivery/profile.sh"，完成后只读重放诊断可用 "$ROOT/delivery/after_profile.sh"。诊断与正式时钟不能并发执行。
原始逐任务分片的路径形式为 结果目录/shards/版本号/格号/任务键.json 和 .zst。JSON 包含签名、派发字段、逐机或逐航次账本及事件 SHA-256。zst 为 zstandard 压缩的 JSON 事件数组。原计划首两个主测试种子另有路径和时隙样本。补测的 logical.csv 映射同配置引用。按需取单格或按现有分片转存即可，不要在剩余 14 GiB 的持久盘上重打全量原始包。
primary/reproduce/changes.patch 记录原文件差异，primary/code、old、historic 中保存实际运行源码。恢复后的项目目录还包括自动监督、故障记录和日志。报告导出应调用 finalize_verified.py 和 report_fix.py。

五、补充诊断
source_detail.csv 从原 NEST48 的共同 OPEN 定位记录提取。cold 为每机前两次定位，with_local 表示有本机候选，不能视为真实航圈标注。rapid 为同机相邻两段付费观测的水平弦速变化绝对值达到对应场景 FIT 的 90% 分位。组别可以重叠。concentration 是同一供体轨迹 ID 的权重合并并归一化后计算的平方和，ne 是平方和的倒数，均只在有正权重供体的窗口统计。没有另外推断航线模板。F_risk 等列为百分数。源信息及分歧诊断均属开盲后解释，不用于改变主假设。

六、交接包与执行记录的区别
locked_plan/design.json 内的 design_only_not_run、原上限 24 和跟踪表“待执行”都属于原始设计文档，已原样留档。实际使用上限 16。实际完成标志为每个目录下的 accepted.json、验收清单和阶段日志。补测为追加探索，不能用作第二轮独立主验证。报告 HTML 使用系统 Python 的 mistune 3.3.3 渲染，数值实验未依赖它。服务器上在 delivery 目录运行 python render.py 可重建离线报告。
