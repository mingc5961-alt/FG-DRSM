from pathlib import Path
import numpy as np,pandas as pd,json
D=Path(__file__).resolve().parent
def read(n):return pd.read_csv(D/(n+'.csv'))
def table(columns,rows):
    def fmt(v):
        if isinstance(v,(float,np.floating)):return '—' if np.isnan(v) else f'{v:.3f}'
        return str(v)
    return '\n'.join(['| '+' | '.join(columns)+' |','|'+'---|'*len(columns)]+['| '+' | '.join(map(fmt,r))+' |' for r in rows])
def main():
    d=read('deadline_equal_risk');e=d[(d.stratum=='all')&(d.target=='5.0')]
    norms=['R16','M8','AMOVFLY','IDF_DS']
    arms=['PS-DS-Tube','KF_plan_width_natural','Cheng Margin','Zhang BAB-AR','Direct Quantile GBDT']
    rate=read('sparse433_vs_blind');rates=rate[rate.seed=='ALL'];field=read('real_bank_lodo');cpu=read('cpu_latency');one=read('remote_id_upper_bound')
    one=one[one.unit=='ALL'];raw=read('real_bank_paired')
    lines=['# WCL v5 开封前外部对手与核心补验',
    '1. **No-Go｜全场景期限优势；Go｜特定机动层。** 固定旧 IMM 中心，1%、3%、5% 三个实测风险点、四个完整面板，PS 相对首要对手 KF 的有效用时差均未取得 95% 下界大于零。在 AMOV 中等机动层、5% 实测风险处，PS 相对 KF、Cheng、Zhang、GBDT 分别多用 0.124、0.090、0.468、0.125 秒，四个逐项区间均在零以上。GBDT 在两个仿真面板的 5% 点都赢过 PS。自适应锚点没有改善 AMOV 的等风险利用率。',
    '2. **Go｜433 笔风险降低；No-Go｜相对纯物理的吞吐优势。** 同名义 5% 时，R16、M8 每场平均分别少交付 42.31、55.92 Mbps，同时少超期 3.37、5.37 个百分点。纯物理头与路线头均无零秒签发。相对原严格分层头的恢复仍然成立。',
    '3. **Go｜AMOV 本场地真实历史改善中心；IDF 的期限收益依赖日期口径和风险点。** AMOV 标准留一日的 3 秒位置误差从 6.89 降至 4.99 米，实际波束寿命从 3.76 增至 5.31 秒。只许使用测试日前的航次时仍达 5.21 米、5.17 秒。IDF 标准留一日在 5% 等风险点多用 0.095 秒，限制为过去日则少用 0.054 秒；1% 点也未见利用时长增益。',
    '4. **Go｜原模型 CPU 推断可量化；1 Hz 是资源参照。** i5-11300H 单逻辑核，原服务 P95 为 8.45 ms，实跑冻结 Chronos-2 第四候选时为 542.55 ms，各计 1,056 笔。AMOV、IDF 的稀疏 FG 实际几何寿命分别比 1 Hz IMM 短 0.033、0.087 秒；在两组仿真的共同起点上，稀疏 FG 的寿命更长。本实验测量推断耗时，未向模拟无线账本追加 CPU 时延。',
    '## 1　期限前沿与对手',
    '表中为实测 5% 超期率时的平均有效用时，单位秒/笔。外部几何方法为仓库对共同移动波束计划的机制适配，不能解释为作者原模型复现。',
    table(['面板','PS','KF 原生宽度','Cheng','Zhang 双轴','直接分位数 GBDT'],[[s,*[e[(e.panel==s)&(e.method==a)].use_s.iloc[0] for a in arms]] for s in norms]),
    '全规律组在此点相对 Cheng 多用 0.234 秒，区间 [0.098, 0.324]；IDF 相对 Cheng 少用 0.266 秒，区间 [−0.422, −0.181]。相对 GBDT，R16 为 −0.064、M8 为 −0.194、AMOV 为 +0.051、IDF 为 +0.388 秒。IDF 强机动层相对 KF 多用 0.197 秒 [0.006, 0.330]，相对 Cheng 的区间跨零。IDF 的 751 个同向复访起点已另列；在 5% 处相对 Cheng 少用 0.527 秒。分层比较是探索性逐项区间，多层比较没有作家族错误率校正。',
    '5% 处，完整模型相对去外库 / 去本机的有效用时差分别为 R16 +0.109 / +0.055、M8 +0.023 / +0.054、AMOV −0.013 / +0.053、IDF +0.171 / +0.188 秒。AMOV 的去外库差异区间跨零；两组仿真中两种来源的增量均为正。消融只改变期限证据，所有中心保留两种记忆。',
    'AMOV 采用 α/2 锚点并在同批校准前缀上重算动态分位数。名义 5% 下实测风险 0.415%→0.035%，有效用时 0.721→0.540 秒。实测风险统一为 5% 后，平均 d/L 从 0.404 降至 0.398，有效用时从 1.092 降至 1.080 秒。缩小初始椭圆后，整体校准会重新分配动态裕度，本轮未观察到预期的利用率提升。',
    '![四面板风险与有效用时](deadline_frontiers.png)',
    '[1%、3%、5%、冻结工作点、运动三层及复访层的绝对指标和配对差](deadline_equal_risk.csv) · [各方法原始网格点](deadline_frontier_points.csv) · [校准设置](fit_info.json)',
    '## 2　433 笔稀疏闭环',
    '每个场景五个种子，每场 433 笔、1.3423 秒。所有方法自行按 EDF 选机。下表是 650 Mbps 到达负载，在 180 秒内实际交付的净吞吐。风险单位为百分比。',
    table(['场景','期限策略','净吞吐 Mbps','超期率 %','传输中失准 %','每场零签发'],[[r.scene,r.policy,r.load_650_mbps,r.risk_pct,r.tx_loss_pct,r.zero] for r in rates.itertuples()]),
    'PS 减纯物理 5% 的配对净吞吐区间为 R16 [−46.80, −39.03]、M8 [−61.79, −50.15] Mbps；超期率差区间分别为 [−4.44, −2.15]、[−7.17, −3.85] 个百分点。纯物理 3% 邻点更接近目标风险，R16 为 226.1 Mbps / 4.29%，M8 为 218.7 Mbps / 5.76%；冻结路线策略为 222.5 / 3.95% 与 209.6 / 3.90%。这三个邻点没有在两组共同夹住路线头的实测风险，不能从这组数据声称等风险闭环净增益。',
    '[三档业务、各来源层的笔数/超期数/超期率、逐种子明细](sparse433_vs_blind.csv) · [成对差及区间](sparse433_paired.csv)',
    '## 3　真实历史外库',
    '两套检索入口均换库，测试航次与同日航次全部排除。标准留一日为回顾性跨日迁移，其他日期可能晚于测试日；要求在线部署时绝无来自测试日之后的信息，应读取 past_days_only。首日没有历史供体，按空库运行。AMOV 标准每折取其余 12 日，IDF 取其余 7 日。每个独立供体保留一个连续 180 秒窗以对齐原库格式：AMOV 使用登记飞行窗，IDF 使用首个足长连续圈段的头 180 秒；测试评分仍覆盖完整两圈。命中表示付费起点实际返回至少一条候选，与最终选择外库修正有区别。',
    table(['面板','外库','独立供体数','旧中心命中 %','期限检索命中 %','3 s 位置 m','3 s 角度 °','实际 L 秒','5% 自身中心 use 秒','5% 固定中心 use 秒'],[[r.panel,r.arm if r.arm!='real_bank' else r.bank_protocol,f'{int(r.donors_min)}–{int(r.donors_max)}',r.center_hit_pct,r.tube_hit_pct,r.position_3s,r.angle_3s,r.L_s,r.use_s,field[(field.day=='ALL')&(field.target==5)&(field.panel==r.panel)&(field.arm==r.arm)&(field.bank_protocol==r.bank_protocol)&(field.center_for_deadline=='same_sim_old')].use_s.iloc[0]] for r in field[(field.day=='ALL')&(field.target==5)&(field.center_for_deadline=='own')].itertuples()]),
    '固定仿真库旧主中心时，AMOV 标准换库在 5% 点仅多用 0.005 秒；放开各自中心后多用 0.321 秒。只取过去日时分别为 −0.017、+0.263 秒，自身中心增量的按日 95% 区间为 [0.179, 0.385] 秒，收益主要随中心改善出现。IDF 标准留一日的相应差为 +0.108、+0.095 秒。IDF 自身中心 5% 增量的按日区间为 [−0.010, 0.192] 秒，尚不足以确认正增益；1% 点方向可以不同。裸 IMM 在其自身中心配纯物理期限，在共同中心列表示同一指向下只给期限头物理信息。各中心的空间指标均用其自身真值寿命计算。',
    '[日级命中、独立供体数量、1% / 5% 及自身/固定中心对照](real_bank_lodo.csv) · [按采集日配对的真实库减仿真库区间](real_bank_paired.csv) · [全部供体身份与日期](lodo_donors.csv) · [逐航次双检索命中审计](retrieval_hit_audit.csv)',
    '## 4　定位频率与 CPU 时延',
    table(['面板','方法','起点数','3 s 位置 m','3 s 角度 °','3 dB 通过率 %','实际 L 秒'],[[r.panel,r.arm,r.n,r.position_3s,r.angle_3s,r.beam_pass_3s_pct,r.L_s] for r in one.itertuples()]),
    '1 Hz 定位加入和各面板一致的观测噪声，使用同一 IMM。在稀疏策略的相同评分时刻，从之前最后一个合法 1 Hz 定位预测至起点加未来时距，不借用下一笔定位。在仿真上两套日历通常不同相，因此定位更新更频繁也不保证每个共同起点都拥有更新的定位。1 Hz 是几何性能的高频资源参照；未对其额外定位扣费后做吞吐比较。',
    table(['配置','环节','样本数','均值 ms','P50 ms','P95 ms','进程 RSS 中位 MiB'],[[r.mode,r.component,r.n,r.mean_ms,r.p50_ms,r.p95_ms,r.rss_median_MiB] for r in cpu.itertuples()]),
    '在独立进程固定单一逻辑核，BLAS、OpenMP、MKL 和 PyTorch 内部线程均为 1，Chronos 使用本地冻结权重、batch=1、每笔真实前向，第四候选与原生/本机/外库共同经过位置反馈选择。两个配置各取 R16、M8 各 560 次付费更新，各剔除前 32 次，每种共 1,056 次。RSS 包含已驻留的航迹库映射页。other 是服务总时长扣除已计时组件后的余项；不同分项的 P95 不能直接求和。运行时本机还有诊断作业，本组数值是这台机器的测量值。',
    '[1 Hz 及稀疏定位逐世界/逐航次输出](remote_id_upper_bound.csv) · [FG 减 1 Hz 的按簇差](remote_id_paired.csv) · [CPU 与内存原表](cpu_latency.csv)',
    '## 口径与复验边界',
    '仿真评价仅加载验证母种子 819974–819978，每组 720 个起点。固定 849 预约表按机轮询，预登记第 1、2、3、4、6、8、12、24、40 笔且有完整 10 秒后续的起点。AMOV 为 13 日 59 航次、2,891 起点；IDF 为 8 日 1,995 起点，复访另列 751 起点。评分阵列 32×32，20 ms 探针，首次超过 3 dB 前的最后安全时刻为 L。期限对比共享逐笔同一旧 IMM 计划和 L。',
    '开发输入仅从已有四个校准母种子的离线缓存重建，未生成其他仿真世界。与既有校准账本逐笔核对指纹，跨场景去重为 1,440 个校准前缀。无评估标签参与训练、校准和运动阈值选择。3 秒内逐段水平真值航向变化取绝对值再累加，去除零位移，开发三分位阈值为 20.30° 和 59.34°；该标签只供评分。PS、消融与 adaptive 使用同一四来源支持与校准样本；去外库同步去除外库越界倍率。GBDT 读取物理与双源角矩、锚点、来源数、绝对匹配代价及含越界倍率的二阶矩，共 551 列，拟合 5% 真实寿命分位数。Cheng 按开发集校准各时距位置半径并转角裕度；Zhang 为仓库两轴角速度/有限差分角加速度的移动指向适配。KF 使用原自然宽度与 32 边形半功率轮廓。',
    '扫描见 workpoints.py。PS 系列保留全部冻结名义风险，并追加共同的 5% 期限倍率扫描；KF、Cheng 扫原生宽度，Zhang 扫几何角裕度，GBDT 扫签发时长。冻结 5% 行中，几何对手的部署点只用开发集选择（开发风险 ≤5% 的最大 use），不强行令评估风险等于 5%。同风险点由相邻策略按概率混合估计；这是实测前沿能力。每笔 use=min(d,L)、U=max(L−d,0)、O=max(d−L,0)。d/L 为 L>0 的逐笔比值均值，可超过 1。正超期 P95 仅对 O>0 计算，混合时使用正超期直方图重新求分位数。',
    '4000 次按母种子/采集日成簇配对抽样，同时重建每个方法的前沿；场内按起点计权。CSV 的 ps_minus 表示 PS 减对手，use 差为正有利，U 与 O 差为负有利。不可配平时留空，未覆盖的重采样在求区间时按不利端处理。单项区间用于诊断，正式模型与统计协议不作调整。',
    '固定期限诊断按锁定代码抽查 288 个签发（含物理对照），最大偏差 0 秒。1 Hz 非整秒外推另用原 IMM 标量方程核验，最大坐标偏差低于 6×10⁻¹⁴ 米。[数值核验记录](replay_audit.json)',
    '## 冻结文件 SHA-256 核验',
    '运行前：'+(D/'hash_before.txt').read_text(encoding='utf-8-sig').strip()+'。运行后：'+(D/'hash_after.txt').read_text(encoding='utf-8-sig').strip()+'。本轮未开启正式封存世界，未写入冻结文件。']
    (D/'REPORT.md').write_text('\n\n'.join(lines)+'\n',encoding='utf8')
if __name__=='__main__':main()

