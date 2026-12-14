# run02 v2 服务器交接

先读 [LIGHT.md](LIGHT.md) 并按其中的调度、同中心消融和旧作业迁移规则实施。默认仅执行 light9，不能把 EDF 候选池全部入队。

本包提供可展开的工作清单、历史复算、条件复跑筛选和新主假设统计脚本。**尚未包含 run02 仿真执行器。** 不要把矩阵直接交给旧 `run.sh`。既有 run01 是只读依据。服务器上的 Codex 先按[研究方案](refine-logs/EXPERIMENT_PLAN.md)适配旧引擎，完成下面的验收再正式跑。只运行已定义的内部方法。命令示例假定空工作区。以启动提示词中指定的隔离路径为准。研究方向与数据版本以本文档和本包为准。

## 一　恢复与只读核对

在 Linux 的空工作目录解压本包，目录名为 `WCL_run02_v2`。准备 Git、curl、Python 3.11 以上和 NumPy。模拟环境另按归档 `environment.txt` 安装，兼容原序列化树。以下是准备与自检命令，不会启动训练或新仿真。路径用实际工作目录拼出，无需假设 /data/coding 存在。

```bash
set -euo pipefail
ROOT="$PWD"
PLAN="$ROOT/WCL_run02_v2"
(cd "$PLAN" && sha256sum -c SHA256SUMS)
git clone --single-branch -b results/wcl-ab-validation-20261212 https://github.com/mingc5961-alt/FG-DRSM.git validation
git -C validation checkout --detach c2b314035d20925541c88fa5a8d82be5b858ef05
A="$ROOT/validation/outputs/WCL_AB_validation_run01"
(cd "$A" && sha256sum -c SHA256SUMS)
python3 -B "$PLAN/selftest.py" "$A"
python3 -B "$PLAN/plan.py" --archive "$A" --out "$ROOT/proposed" --expand
python3 -B "$PLAN/recheck.py" "$A" --out "$ROOT/rechecked"
```

若已恢复，请直接设置相同的 ROOT、PLAN、A，核验提交和校验和后复用现有内容。先做上面的读表自检。完整模拟还需要历史源码、数据、旧树和必要的旧回执。从上面的 ROOT 执行下列命令。旧分片如已在另一份副本内恢复且验证通过，可直接复用。大文件全量恢复预留 45 GB 以上，历史数据、新世界和事件档另计。

```bash
git clone --no-checkout https://github.com/mingc5961-alt/FG-DRSM.git source
git -C source checkout --detach 7442228dea195529ba0b2984bee2bf831d4e8eca
export FG_ROOT="$ROOT/source"
export AMOVFLY_LOCAL_DIR="$FG_ROOT/datasets/multilap_audit"
(cd "$FG_ROOT" && python3 -B restore_server.py && python3 -B outputs/WCL_v6_Freeze_20261208/verify_freeze.py)
python3 -B "$A/release/restore_release.py" receipts fit development world --dest "$ROOT/run01_data" --cache "$ROOT/cache/run01" --jobs 2
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 BLIS_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
```

要求历史校验 49/49、128/128，run01 归档 155 个哈希匹配。新程序和缓存全部写到独立目录 `$ROOT/outputs/WCL_AB_validation_run02_v2`。复制所需代码文件，禁止继承旧的工作点锁、模拟回执、计时 npz 或旧执行脚本的启动条件。原恢复程序只在正确仓库根执行。[旧数据发布](https://github.com/mingc5961-alt/FG-DRSM/releases/tag/wcl-ab-validation-20261212) · [旧运行说明](https://github.com/mingc5961-alt/FG-DRSM/blob/c2b314035d20925541c88fa5a8d82be5b858ef05/outputs/WCL_AB_validation_run01/README.md)

## 二　文件与开发接口

| 文件 | 用途 |
|---|---|
| `archive_inputs.json`、`build_inputs.py` | 8 个归档文件的哈希、旧日历、9 个旧倍率、旧成本均值及 32 个错族格。可用 `python3 build_inputs.py "$A" new_index` 在空目录复建。 |
| `design.json` | 设计草案，含范围、38 个选点、36 个计时路径、检验和任务量。`status` 表示未执行。 |
| `matrix.csv`、`development.csv` | 正式及旧纠错的 550 格、开发最多 912 格。按 `cell` 与展开键连接。 |
| `jobs.csv.gz` | 45,060 个固定键。按前序依赖执行。 |
| `edf_pool.csv.gz`、`tune_gate.py` | 43,776 个可选调参键。每轮只执行 next_edf.csv 里出现的任务。 |
| `tree_sources.py`、`tree_effects.py` | 源端去泄漏、配对训练及 48 对的探索性统计。 |
| `gate_backtest.py`、`gate_backtest.csv` | 对归档数据回放同网格筛选和穷举结果，验证选点一致性。 |
| `repair_dependencies.csv`、`conditional.json` | 旧配置与选点的依赖。随包 conditional 标为等待纠错结果，0 不能解释为已确认无变化。 |
| `run01_pairs.csv`、`capacity_check.json` | 可复核的旧归档二次分析，新增满缓冲估计、配对区间与非规律机计数。risk_pp 是百分点。 |
| `claims.py`、`selftest.py` | 新主张分析和临时合成输入自检。后者的数值不可作为研究结果。 |

`plan.py --offset N` 会将新四段一起平移，历史段不动。仅在开盲前且发现碰撞时使用，重新生成锁和签名。内置只能检查已知种子段，必须额外扫描服务器历史、实验索引、拟合数据、供体库和其他分支可获得的运行记录。逐个冲突确认是真实母种子或哈希数字片段，保留审计证据。

树模型量化纠错后导出 `corrected_points.json`，键与 `archive_inputs.json` 的 `points` 完全相同，值是九档中重新选出的实际倍率。执行下列命令列出旧任务的增量，不改原目录。若已平移，沿用相同 offset。

```bash
python3 -B "$PLAN/plan.py" --archive "$A" --corrected "$ROOT/corrected_points.json" --out "$ROOT/locked_plan" --expand
```

增量任务按 `conditional.json` 的旧 task_id 连接旧 `tasks.csv`，取每个任务对应的修正倍率和原始时钟。在新版本单列旧纠错，保留原任务 ID 作外键。R0 内 CQR 使用相同修正后的默认倍率。资格或校准核查变化单列，脚本只判断倍率变化。

### 对旧执行器的改造

1. `binding.py` 沿用历史提交断言。`audit.py`、`prelock.py`、`execute.py`、`reporting.py`、`run.sh`、仪表盘均改为清单驱动。清除固定种子范围、旧配置数及老方法循环。`panel=FORK` 映射为单一 R16 底图加独立分叉干预。`OLD` 从旧日期和旧世界恢复，`TEST/NEST` 同一个母种子只生成一份基础世界，每个策略在独立副本上修改。
2. `heads.py`、`sources.py` 按研究方案实现 arm 白名单。`method` 是可复用的代码入口。`arm` 决定实际干预和计时，`scale_key` 决定读哪个倍率。`H0` 等保留原来源计数，`SL/SE` 按移除后的候选重建矩、交叉项和分层。测试屏蔽源随机替换后，给定共同中心，禁用信息不能再改变纯单源头。F 与 AS/AJ 读取各自的内层参数。`B2_FIXED` 的倍率跟随 F，`B2_FORM` 即使在 433 也读自己的 849 倍率。`GC/GH` 必须拆开选路和候选构造的门限。
3. `benchmark.py` 每轮完整重置各轨迹状态，使用相同旧观测带，单物理核亲和，轮次分别为按登记顺序、逆序、循环平移 12 个位置。逐调用存纳秒及输入标识。按 36 个臂各自汇总 P95，禁止复用旧同名文件。旧修复只认原始时钟。算法计时关闭诊断写盘与真值计算，真实热路径必须保留。
4. `calibration.py` 从连续值计算 `RAW_ONCE`，只可复用 OPEN。同一格按设计网格一次性给出全部九档的 OPEN 评分。按 LIGHT.md 调用 tune_gate.py，按需派发的 EDF 每倍率独立闭环。`CHECK` 只读 LOCKED 倍率。`NM` 的开发 OPEN 用自身中心，只为选点。输出完整选点表、逐格风险上界、tune_ok、check_ok、失败原因及逐轮调度证据。锁定输入和代码，再锁时延、内层参数，再锁外层选点与核查结果。保留各阶段哈希、时间戳和代码差异。
5. `simulation.py` 与 `ledger.py` 增加固定定位序列回放、每机间隔诊断、同轨容量和新时钟。`REPLAY_F` 只读取同种子同场景 F 的实际定位时刻及 UID，K 重新买入观测，反方向同理。两臂必须等待对应 B1 原生序列。`COMMON_8MS` 只替换时延。`ADAPT` 映射到旧码本选择器，记录每次真实孔径，计算开销计入 P95。所有未显式改变的设置沿用旧规则，含 ARCHIVE pilot、原 AMC、3.1 ms 定位、原波束切换、无额外恢复、旧计划在计算时只用至自身到期。
6. `stress.py` 重做真族标记、等规模库和分叉方向检验，缓存键含库种类、目标族、生成器版本。旧两库只修标签，新增 SAME96 令每条为真族，BALANCED96 按索引模 3 循环，用旧合成库的随机流。随机机统一 BALANCED96。空库、外库和真实日期库切换时必须恢复所有全局状态。`flight.py` 的 TRACE_BOTH 在相同计划上同时输出 OPEN 和延迟链路结果，真实日期按 `day_map.csv` 映射回原 slot。
7. 每项使用输入哈希、代码、时钟、世界、倍率、版本和任务字段做签名。临时写盘后原子改名。续跑只接受签名与文件校验均正确的项。未完成时仅展示数量、失败及资源。对角线、日历、时钟守恒、供体资格和无泄漏测试都通过后解盲。不得把旧结果写回新表填缺项。

## 三　资源与验收

48 核按机器标称，先检查容器配额、实际亲和性、物理核和内存。并发上限为 24 个工作进程，同时最多用可用 CPU 的一半并预留至少 25% 内存。仅在 FIT 测 8、16、24 档中能容纳的档位，按 PSS 和吞吐选稳定并发。共享只读库，计时阶段暂停同项目其他计算。

按旧逐任务成本，默认若平均每点各跑 1–2 个 EDF 档，估计约 79–86 核时，九档全跑约 138 核时。另计 3 个新增受限模型训练、旧数据修复、新机单核计时和数据准备，不承诺墙钟时间。资源估算见 [LIGHT.md](LIGHT.md)。

### 解盲前的交付条件

- 历史锚点重放、旧新点差异、9 点变更记录、错族计数与新真族断言表齐全。旧量化纠错另外检查 640 个旧 OPEN 前缀，变点 EDF 核查按需补算。
- 先用 FIT 两个母种子 × 两场景做端到端冒烟，另用边界单元测试。检查第一个 3 dB 失败、无候选、零期限、10 s 截帽、433 移动门限、时延跨越有效期、交叉回放对角线、同一日供体剔除和错误库方向。
- 默认评估 30,468 项、开发 14,592 + 128k 项、开发评分 53,504 + 128k 行，k 为已执行的选点与倍率组合总数。已执行的 EDF 和有跳过证明的 PRUNED 合计 43,776 个键。条件增量单列，兼容模式按 LIGHT.md 与生成清单对账。统计前对比预测器输入、中心、逐世界、逐机、逐日、逐航次、事件和时隙分母。相互排斥的整世界时钟误差 ≤10⁻⁶ s，交付换算误差 ≤10⁻⁶ Mbps。版本号只用一个总冻结哈希，内含旧修复与新实验分区的独立记录。
- 所有任务写出逐笔 d、L、时间、UID、中心签名、实际分支、候选数、来源权重、门限、速度偏置、孔径和服务账本。主同前缀实验另存可重建的中心与候选索引、输入签名和权重，至少在预定首两个种子保存完整路径和时隙样本。禁止把完整真值或将来定位序列传给预测器。
- 对外报告同时给出符合、未达标、不确定、缺测和重复干预。旧曲线与新确认图例分开。生成 SHA256SUMS、分片清单、运行环境、复核脚本和完整失败日志。

### 主张统计接口

完成全量验收后，将固定评估矩阵的每个键写入 `evaluation.csv` 一行，旧条件增量另表。最低字段为 `version,task_id,status,issued,eligible,events,effective,mbps,prefix_hash,centers`。`effective` 是有效秒数之和，`mbps` 是网络平均值，OPEN 的 mbps 可空。OPEN 主比较需要相同的外生历史及指向哈希。`status=OK` 指运行和验收成功，科学结论失败也应保留。`eligibility.csv` 每个倍率键一行，含 `version,scale_key,tune_ok,check_ok`，后两列为 0 或 1，四项校准核查必须全部通过。先验证逐格核查表与汇总标志相符。

```bash
python3 -B "$PLAN/claims.py" "$ROOT/locked_plan" evaluation.csv eligibility.csv --out inference
python3 -B "$PLAN/tree_effects.py" "$ROOT/locked_plan" evaluation.csv eligibility.csv tree_effects.csv
```

主检验输出 `atomic.csv` 和 `joint.csv`，另表 `tree_effects.csv` 仅作探索。claims.py只执行预设 12 项检验，不替代数据完整性、资格溯源、功效、日回放、调度交叉与附图分析。正式执行前必须在目标服务器再运行自检，锁存环境和输出。
