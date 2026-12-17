"""Generate a Chinese report from the complete audited matrix, including unfavorable results."""
from analyze import *
def fmt(x,k=3):
    if x is None or not np.isfinite(x):return 'NA'
    return f'{x:.{k}f}'
def interval(row,k=3,rel=False):
    x,lo,hi=(row.relative_gain_pct,row.rel_lo95,row.rel_hi95) if rel else (row.left_minus_right,row.lo95,row.hi95)
    return f'{fmt(x,k)} [{fmt(lo,k)}, {fmt(hi,k)}]' if np.isfinite(lo) else f'{fmt(x,k)} [区间不确定]'
def conclusion(r):
    if r.both_risk_ok!=1:return '至少一方风险资格不足'
    if r.supported_left_advantage==1:return 'F 有优势'
    if r.supported_right_advantage==1:return '对手有优势'
    return '区间不支持优势'
def report():
    out=[]
    def p(text=''):out.append(str(text)+'\n')
    def tab(names,data):
        out.append('|'+names+'|')
        out.append('|'+('|'.join(['---']*(names.count('|')+1)))+'|')
        for line in data:
            assert len(line)==names.count('|')+1
            out.append('|'+'|'.join(map(str,line))+'|')
        out.append('')
    def figure(name,title):
        p(f'![{title}](figures/{name}.png)\n\n{title}。[PDF](figures/{name}.pdf) · [SVG](figures/{name}.svg)')
    core=['F','K','NM','C4-A','C4-81','C7-A','C7-81']
    opponents=['C4-81','C7-81']
    cs=frame('center_summary')
    c=cs[cs.horizon==3].set_index(['panel','arm'])
    h=frame('hold_summary').set_index(['panel','arm'])
    d=frame('edf_summary').set_index(['panel','clock','arm'])
    q=frame('contrasts')
    t=q[(q.section=='center')&(q.horizon==3)].set_index(['panel','left','right','metric'])
    hold=q[q.section=='hold'].set_index(['panel','left','right','metric'])
    edf=q[q.section=='edf'].set_index(['panel','clock','left','right','metric'])
    match=frame('equal_risk').set_index(['panel','target_pct','left','right'])
    fit=frame('fit_diagnostics').set_index(['panel','arm'])
    cal=frame('calibration').set_index('arm')
    qual=read(N/'test_lock.json')['qualified']
    choices=read(N/'choice_lock.json')['choices']
    hist=frame('history_regression')
    timing=frame('latency').set_index('arm')
    tr=frame('training_manifest').set_index('arm')
    timing_hw=read(N/'timing/hardware.json')
    turns=read(L/'turn.json')['cuts']
    assert len(hist)==hist.matched.sum()==1920
    p('# FG-DSRM 与扩量训练神经模型的同世界配对实验')
    p('run03 · 192 个母种子 · 每个种子各含 R16 和 M8 · 15 个主方案 · 19,584 个 TEST 格')
    p('## 四个主要结果')
    p('**复现通过。** 首个母种子 9624000 的八项验收全部匹配。独立运行的五个原方案共 1,920 条 HIST EDF 记录通过全量回归。全部 19,584 格已逐笔重算观测指纹、几何寿命、期限与事件，EDF 另重算选机和无线账本。')
    p('**扩量后的预测变化。** 下表比较每条航迹 81 个锚点与同一采样方式下的单锚点 G。3 s 位置和角度为相对误差下降百分比，命中为百分点变化。负数表示退步，方括号为逐对比配对 95% 区间。')
    tab('场景|网络|位置下降 %|角误差下降 %|命中变化 pp',
        [(g,a,interval(t.loc[g,a,'{}-G'.format(a[:2]),'rmse'],2,True),interval(t.loc[g,a,a[:2]+'-G','angle'],2,True),
          interval(t.loc[g,a,a[:2]+'-G','hit_pct'],2)) for g in PANELS for a in opponents])
    p('**相同中心与匹配风险。** F 与 K 在 OPEN 的全部 326,016 条中心及 308,352 条可评几何寿命逐笔相同。下表按左减右给出冻结点有效保持时间和 1.5% 风险处的曲线差。后者仅用于固定观测解释。')
    def support(g,r,a,b):
        x=match.loc[g,r,a,b]
        if not np.isfinite(x.estimate_s):return 'NA'
        if x.status!='CI':return fmt(x.estimate_s)+'（探索）'
        return f'{fmt(x.estimate_s)} [{fmt(x.lo95)}, {fmt(x.hi95)}]'
    tab('场景|左减右|冻结点 ΔT 秒|冻结点 ΔR pp|1.5% 曲线 ΔT 秒',
        [(g,'F − '+b,interval(hold.loc[g,'F',b,'T']),interval(hold.loc[g,'F',b,'R_pct']),support(g,1.5,'F',b)) for g in PANELS for b in ['K']+opponents])
    p('**统一时延和本机时延。** 下表为 F 减事先指定的 81 档对手。G 和 Gmin 的单位为 Mbps，风险差用百分点。判读要求双方均有开发资格，双方对应 TEST 风险上界均不超过 1.5%，且 G 的区间不跨零。')
    def edf_row(g,clk,b):
        z=edf.loc[g,clk,'F',b,'mbps']
        return (g,clk,b,interval(z,2),interval(edf.loc[g,clk,'F',b,'R_pct']),interval(edf.loc[g,clk,'F',b,'min_user'],2),conclusion(z))
    tab('场景|时钟|对手|ΔG|ΔR|ΔGmin|同一风险约束判读',[edf_row(g,k,a) for g in PANELS for k in ['COMMON8','LOCAL95'] for a in opponents])
    for g in PANELS:
        for a in opponents:
            z=edf.loc[g,'HIST','F',a,'mbps'];same=edf.loc[g,'COMMON8','F',a,'mbps']
            if z.supported_left_advantage==1 and same.supported_left_advantage!=1:
                p(f'{g} 对 {a} 的 HIST 优势未获统一 8 ms 对照支持，历史硬件或时钟差异可能参与了该结果。')
    p('### 中间档和负结果')
    patterns=[]
    for g in PANELS:
        for a in NEURAL:
            goal=a+'-81'
            for level in ['8','32']:
                b=a+'-'+level;better=[]
                for k,label in [('rmse','位置误差'),('angle','角误差'),('hit_pct','命中率')]:
                    r=t.loc[g,goal,b,k]
                    if (r.left_minus_right>0 if k in LOWER else r.left_minus_right<0):better.append(label)
                if hold.loc[g,goal,b,'T'].left_minus_right<0:better.append('OPEN 有效秒数')
                if edf.loc[g,'HIST',goal,b,'mbps'].left_minus_right<0:better.append('HIST 吞吐')
                if edf.loc[g,'HIST',goal,b,'min_user'].left_minus_right<0:better.append('HIST 最低单机')
                if better:patterns.append((g,b,goal,'、'.join(better)))
    if patterns:tab('场景|中间档|主对手|中间档点估计占优的项目',patterns)
    else:p('8 和 32 两档的主要性能点估计均未超过同系列 81 档。')
    p('以上逐项点估计不用于选择模型。所有时距、分层、失败与未达风险资格的结果均保留。R16 与 M8 使用同一批 192 个母种子。本轮是原公开世界上的追加配对验证，未增加独立确认样本，未并入原 12 项 Holm 检验。')
    p('## 表一　固定观测预测')
    p('每场固定轮询 849 次，以观测时刻不晚于 170 秒的 803 个起点计分。三维欧氏距离的平方先合并再开根，角度为归一化视线内积的反余弦。命中按 32×32 阵列方向增益损失不超过 3 dB 判断。主时距为 3 秒。')
    tab('场景|方案|RMSE 米|平均夹角 °|命中 %|径向绝对误差 米',
        [(g,a,fmt(x.rmse),fmt(x.angle),fmt(x.hit_pct),fmt(x.radial)) for g in PANELS for a in ALL for x in [c.loc[g,a]]])
    tab('场景|左减右|位置下降 %|角误差下降 %|命中变化 pp|位置逐种子胜率 %',
        [(g,'F − '+b,interval(t.loc[g,'F',b,'rmse'],2,True),interval(t.loc[g,'F',b,'angle'],2,True),interval(t.loc[g,'F',b,'hit_pct'],2),fmt(t.loc[g,'F',b,'rmse'].win_pct,1)) for g in PANELS for b in opponents+['NM']])
    figure('01_coverage','图一　离线覆盖与固定观测 3 秒预测。A、R 分列，连线仅连接嵌套训练档')
    p('### 漂移、采样与覆盖')
    p('R 与 A 的差异包含训练设备和实现影响。G 与 R 切换起点和历史采样，81 与 G 改变覆盖和总更新次数。81 与 A 给出整体变化。相对改善以右侧为分母。')
    tab('场景|左减右|位置下降 %|角误差下降 %|命中变化 pp|ΔT 秒|HIST ΔG Mbps',
        [(g,l+' − '+r,interval(t.loc[g,l,r,'rmse'],2,True),interval(t.loc[g,l,r,'angle'],2,True),
         interval(t.loc[g,l,r,'hit_pct'],2),interval(hold.loc[g,l,r,'T']),interval(edf.loc[g,'HIST',l,r,'mbps'],2))
         for g in PANELS for fam in NEURAL for kl,kr in [('R','A'),('G','R'),('8','G'),('32','G'),('81','G'),('81','A')]
         for l,r in [(fam+'-'+kl,fam+'-'+kr)]])
    p('### 分层')
    p(f'转角层取未来 3 秒每 20 ms 相邻位移的三维绝对转角之和，任一速度低于 0.5 m/s 的相邻对略去。FIT 的 51,392 条记录确定两个界点 {fmt(turns[0])}° 和 {fmt(turns[1])}°，边界归入较高一层。分层只用于评分。')
    strata=frame('turn_strata')
    st=strata[strata.horizon==3].set_index(['panel','stratum','arm'])
    tab('场景|分层|记录数|F RMSE 米|C4-81 RMSE 米|C7-81 RMSE 米|F 角度 °|C4-81 角度 °|C7-81 角度 °',
        [(g,l,int(st.loc[g,l,'F']['n']),*[fmt(st.loc[g,l,a][m]) for m in ['rmse','angle'] for a in ['F']+opponents])
          for g in PANELS for l in ['fix1-3','fix4-8','fix9-16','fix17+','turn0','turn1','turn2']+(['repeat','aperiodic'] if g=='M8' else [])])
    p('fix 表示每机更新序号，turn0 到 turn2 按转角递增。M8 的 repeat 和 aperiodic 分别表示重复和非周期航线。全时距 1、2、3、5、7、10 秒明细见 [中心表](center_summary.csv) 和 [分层表](turn_strata.csv)。位置与角度可能不同向，径向误差可影响位置而不等比例改变视线方向。')
    p('## 表二　期限和风险')
    p('寿命 L 用 501 个 20 ms 探针确定，取首次超出 3 dB 前的最后通过时刻。T 是 min(d,L) 的均值，U、O 分别为提前浪费和正超期的全样本均值。逐笔核对 T+U 与 L、T+O 与 d 的均值。风险 R 的分母含零签发，事件为 d 大于 L 加 10⁻⁸ 秒。上界为单侧 95%。')
    tab('场景|方案|倍率|L 秒|d 秒|T 秒|U 秒|O 秒|正超期 P95 秒|零签发 %|截尾 %|R %|上界 %|资格',
       [(g,a,fmt(x.scale,2),*[fmt(x[m]) for m in ['mean_L','mean_d','T','U','O','p95_positive_O','zero_pct','capped_pct','R_pct','upper95_pct']],
         '诊断' if a==DIAG else '通过' if x.qualified_here==1 else '未通过') for g in PANELS for a in OP for x in [h.loc[g,a]]])
    p('F-Phys432 只对 F 的 OPEN 实算中心重新计算物理矩阵期限，显示原始倍率 1.00 的诊断值，不进入 EDF。K 使用自然宽度 KF。432 个键独立于新神经模型训练，无法证明它们独立于旧 F 的全部开发。不同方案冻结倍率不同，表中不作等风险解释。')
    figure('02_frontier','图二　九档期限倍率与非支配前沿。下方横线覆盖可插值区，空白处不外推')
    p('按风险去重取最大 T，再剔除受支配点。按相邻点线性插值，重抽时重新构造双方曲线。有效重抽比例不足 95% 时仅作探索，NA 表示观察点无共同支持。该读数不能作为线上承诺。')
    tab('场景|左减右|目标 R %|左 T 秒|右 T 秒|ΔT 秒|有效重抽 %',
        [(g,a+' − '+b,fmt(r,1),fmt(z.left_T),fmt(z.right_T),support(g,r,a,b),fmt(z.valid_pct,2))
         for g in PANELS for a,b in [('F','K'),('F','C4-81'),('F','C7-81'),(DIAG,'C4-81'),(DIAG,'C7-81')] for r in RISK for z in [match.loc[g,r,a,b]]])
    p('## 表三　真实 EDF 闭环交付')
    p('前 16 次初始化，后 833 次按各自已生效计划的最早到期时刻、观测时刻和机号依次破同分。每次先应用已就绪的计划，原计划在过渡期内仍可服务，期限终点始终由观测时刻加 d 确定。各方案独立选机，TDMA 数据轮询另行运行。最后 46 次参加交付，风险仍按前 803 次计算。')
    p('G 是 180 秒的总交付 Mbps，Gmin 是每世界先取 16 架最低单机 Mbps 再跨世界平均。容量按满队列计算。可服务比例使用允许服务时间除以扣除定位、切换和恢复的数据时间，失准比例为失准传输时间除以实际传输时间。分母为零时记 NA。')
    descriptions={'HIST':'继承归档秒值，扩量模型按系列使用历史时延，属于固定时钟反事实。','ZERO':'各方案时延均为 0，给出理想执行条件。','COMMON8':'各方案均为 8 ms，控制计算时延差异。','LOCAL95':'各方案使用新机单核实测 P95，包含平台和实现影响。'}
    for k in CLOCKS_TEST:
        p('### '+k)
        p(descriptions[k])
        tab('场景|方案|时延 ms|G|Gmin|满队列容量|T 秒|R %|上界 %|失准 %|可服务 %|间隔 P95 秒|尾队列 Mbit|资格',
            [(g,a,fmt(x.delay_ms),fmt(x.mbps),fmt(x.min_user),fmt(x.capacity_mbps),fmt(x['T']),fmt(x.R_pct),fmt(x.upper95_pct),
              fmt(x.bad_pct),fmt(x.serving_pct),fmt(x.p95_gap),fmt(x.tail_bits/1e6,2),'通过' if x.qualified_here==1 else '未通过')
             for g in PANELS for a in (ALL if k=='HIST' else core) for x in [d.loc[g,k,a]]])
    figure('03_edf_difference','图三　F 与各对手在历史和统一时延下的吞吐差。空心点表示风险资格不足')
    tab('场景|时钟|F 减对手|ΔG Mbps|相对增益 %|G 胜率 %|ΔGmin Mbps|同一风险约束判读',
        [(g,k,b,interval(x,2),interval(x,2,True),fmt(x.win_pct,1),interval(edf.loc[g,k,'F',b,'min_user'],2),conclusion(x))
            for g in PANELS for k in CLOCKS_TEST for b in ['K','NM']+opponents for x in [edf.loc[g,k,'F',b,'mbps']]])
    p('只有双方通过开发与当前场景风险资格，并且配对 G 差区间支持时，才报告同一风险约束下的优势。未对 EDF 扫描完整风险曲线，闭环表不能说明等风险优势。')
    figure('04_latency','图四　四种固定执行时延下的交付和风险。虚线水平线为风险参考值，资格按上界判定')
    p('### 服务机制诊断')
    flip=[]
    for g in PANELS:
        for a,b in comparisons(ALL):
            for k in CLOCKS_TEST:
                if (g,k,a) not in d.index or (g,k,b) not in d.index:continue
                m=d.loc[g,k,a];n=d.loc[g,k,b]
                if (m.mbps-n.mbps)*(h.loc[g,a]['T']-h.loc[g,b]['T'])>=0:continue
                flip.append((g,k,a+' − '+b,fmt(h.loc[g,a]['T']-h.loc[g,b]['T']),fmt(m.mbps-n.mbps),fmt(m.serving_pct-n.serving_pct),
                             fmt(m.p95_gap-n.p95_gap),fmt(m.bad_pct-n.bad_pct),fmt(m.delay_ms-n.delay_ms)))
    if flip:
        p('以下配对的 OPEN 有效秒数与 EDF 吞吐变化相反，列出可服务时间、定位间隔、失准和时延的同向差值。EDF 观测历史随选机改变，无法从这些差值单独识别因果贡献。')
        tab('场景|时钟|左减右|ΔT 秒|ΔG Mbps|可服务 pp|间隔 P95 秒|失准 pp|时延 ms',flip)
    else:p('预列配对中未观察到 OPEN 有效秒数与 EDF 吞吐方向相反的点估计。两者量纲和观察历史均不同。')
    p('## 校准、开发资格与计时')
    p('每个新权重使用同一组 432 个独立校准键重新计算物理期限头，取 0.05 档。旧 A 直接使用原顶层 q。F、K、NM 保留原内层参数。旧五臂沿用原 TUNE、CHECK 与倍率。其余模型按各自 HIST 时钟独立选一次倍率。')
    p('TUNE 在 64 对世界的 OPEN 重评分九档，按原规则按需申请每档 128 场 EDF。在四格风险均不超过 1.2% 时最大化两场景平均 OPEN T，同分优先最小最坏风险与较小倍率。无可行解则按全网格最小最坏风险和较小倍率确定诊断点。锁定后用另 64 对 CHECK 的四格单侧风险上界验收，任一退化或超过 1.5% 均不合格。未用 CHECK 或 TEST 重新选择。')
    check=frame('check_groups').set_index(['arm','panel','mode'])
    def qualification(a):
        u=[check.loc[a,g,mode].upper95 for g in PANELS for mode in ['OPEN','EDF']]
        return [a,fmt(cal.loc[a].q05,5) if a in cal.index else '原封存',fmt(choices[a]['scale'],2),qual[a]['tune_ok'],
                *[fmt(x*100) for x in u],qual[a]['check_ok'],qual[a]['risk_ok']]
    tab('方案|物理头 q|倍率|TUNE|R16 OPEN 上界 %|R16 EDF 上界 %|M8 OPEN 上界 %|M8 EDF 上界 %|CHECK|开发资格',[qualification(a) for a in ALL])
    p(f'F-Phys432 的 q 为 {fmt(cal.loc[DIAG].q05,5)}。完整的 432 键签名及权重签名见 [校准表](calibration.csv)。')
    p(f'单核计时使用 {timing_hw["model"]} 的逻辑核 {timing_hw["core"]}，同核线程列表为 {timing_hw["siblings"]}。以历史 5,094 个已核验输入预热 128 次，轮换顺序三轮合并 15,282 个原始样本。每臂按世界重置状态，单线程、批量 1，计入 buy 和 choose_pair，排除观测构建、载入和写盘。')
    tab('方案|P50 ms|P95 ms|P99 ms|峰值 RSS MiB|兄弟线程最大忙占比 %|越过下次决策 %|计算重叠 %',
        [(a,fmt(x.P50_ms),fmt(x.P95_ms),fmt(x.P99_ms),fmt(x.rss_peak_mib,1),fmt(100*x.sibling_max,1),
          fmt(y.over_next_pct),fmt(y.overlap_pct)) for a in core for x in [timing.loc[a]] for y in [d.loc['R16','LOCAL95',a]]])
    p('越过下次决策和服务重叠分别检查计算结束晚于下次定位开始或结束的比例，按相同日历的 848 个相邻间隔统计。仿真不模拟处理器排队，不能据此断言满足实时部署条件。')
    p('## 训练与匹配步数诊断')
    p('外库为原 16,384 条 180 秒航迹。R 重放 D1 输入，逐数组核对原哈希。G、8、32、81 在 10 到 170 秒每 2 秒的 81 个候选点上做嵌套取样，每个锚点只有一种带噪稀疏历史。训练噪声三轴独立，标准差 0.7 米，回放沿用原世界观测误差。原开发与校准的 1,440 个去重前缀按原分组分作 1,008 和 432 个。')
    p('C4 为两层宽 64 的 GRU，至多 16 个观测，另加 1,008 个开发样本。C7 在过去 15.5 秒插值 32 点，三个位置通道独立预测，LoRA 仅训练四个张量、36,096 个参数，不加开发样本。神经模型在线禁用外库、本机残差和圈次提示。F 保留在线双源记忆。双方共享历史数据来源，可用信息和计算量仍有差异。')
    p('原始训练种子 12072026，单张 Quadro RTX 6000，FP32，禁用 TF32，有效批量 32，AdamW，梯度范数上限 1。各档独立初始化。C4 训练四轮，学习率 0.0003。C7 训练一轮，学习率 0.0001。保留最后一轮。逐步损失与梯度见各模型目录。')
    tab('方案|每轮外库曝光|每轮开发曝光|总步数|秒|显存峰值 MiB|最后一轮损失',
        [(a,int(x.external),int(x.development),int(x.steps),fmt(x.seconds,1),fmt(x.peak_mib,1),fmt(read(M/a/'training.json')['epochs_log'][-1]['loss'],5)) for a,x in tr.iterrows()])
    p('MATCH 将 G 重复到与 8 档完全相同的样本曝光与优化步数，仅在 FIT 上诊断。对应变化不能外推为 81 档覆盖的纯因果效应。')
    tab('场景|方案|3 秒 RMSE 米|夹角 °|命中 %',
       [(g,a,fmt(x.rmse),fmt(x.angle),fmt(100*x.hit)) for g in PANELS for a in ['C4-MATCH','C4-8','C7-MATCH','C7-8'] for x in [fit.loc[g,a]]])
    p('## 复现、局限与审计')
    p('使用固定提交 ff5b008、b790d25、7442228、c2b3140 和 Chronos-2 底座修订 29ec3766。首次本机默认指令路径在 R16 第 1 笔产生中心字节差异，输入首差在第 16 笔。原生与 AVX2 实算中心的最大欧氏偏差为 3.922×10⁻¹¹ 米。恢复原机兼容的 AVX2 数值路径后通过原始阈值，未降低精度。C7 附加事件包请求返回 404，改以归档逐种子 event_sha 核验新算事件流的完整压缩字节。')
    p('704 个世界文件和 6 个计时输入已核验。全程锁定 180 秒、16 架、849 次定位、28 GHz、400 MHz、32×32 阵列、650 Mbps 业务到达和原 AMC。每场核验定位占用 2.6319 秒、六项时长合计 180 秒、每机交付与总量一致。历史回归逐行见 [历史回归表](history_regression.csv)。最终冻结验签 v5 49/49、v6 128/128。')
    p('6,144 条 TEST 航迹与原外库按前 180 秒 float32 三维坐标逐字节比对未发现整轨重复，不能排除航线族相似。R16 为重复任务，M8 含 8 架非周期航线。仿真不覆盖实飞、其他定位预算或其他调度策略。')
    p('统计在各场景内按母种子排序，以 20261213 为种子做 10,000 次同索引配对重抽。RMSE 先合并平方和再开根，T 和 R 分别按累计有效秒数和事件数除以可评数。区间用基本法，单侧风险上界取点估计减去重抽偏差的 5% 分位数。极差低于 10⁻¹⁴ 或非有限时不报告区间。风险曲线另按可用重抽计算。')
    p('配对差统一为左减右，风险和命中为百分点。相对误差下降为右减左再除以右，吞吐相对增加为左减右再除以右。零分母记 NA。胜率以有效母种子为分母，平局不计胜。区间仅反映世界重抽的不确定性，不包含训练随机性，未作多重校正。')
    p('完整复查入口为 [执行命令](REPRODUCE.md)、[按项对照](contrasts.csv)、[各臂各风险的支持程度](equal_risk.csv)、[失败与不确定项](failures.csv)、[逐场索引](results/test_index.csv)、[单机账本](edf_by_uav.csv)、[实验清单](EXPERIMENT_TRACKER.md) 和 [资源实耗](results/resources.csv)。')
    write(N/'REPORT.md',('\n'.join(out)+'\n').encode())
if __name__=='__main__':
    from test_matrix import locked
    assert read(L/'test_complete.json')['version']==locked()[1]
    assert 'ok=128, bad=0, missing=0' in (N/'freeze_final.txt').read_text()
    report()
