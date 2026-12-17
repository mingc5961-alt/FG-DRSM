"""Generate the three-model report after the signed, final TEST readback."""
from analyze import *
ARMS=['F','C4-81','C7-81']
def fmt(x,k=3):
    return f'{x:.{k}f}' if np.isfinite(x) else 'NA'
def interval(x,lo,hi,k=3):
    if not np.isfinite(x):return 'NA'
    if not np.isfinite(lo):return fmt(x,k)+' [区间不确定]'
    return f'{x:+.{k}f} [{lo:+.{k}f}, {hi:+.{k}f}]'
def delta(row,k=3):return interval(row.left_minus_right,row.lo95,row.hi95,k)
def gain(row,k=2):return interval(row.relative_gain_pct,row.rel_lo95,row.rel_hi95,k)
def report():
    lock=read(N/'test_lock.json');s=lock['dev']['design'];n=s['pairs']
    cs=frame('center_summary')
    center=cs[cs.horizon==3].set_index(['panel','arm'])
    hold=frame('hold_summary').set_index(['panel','arm'])
    edf=frame('edf_summary').set_index(['panel','arm'])
    contrasts=frame('contrasts')
    primary=contrasts[((contrasts.section=='center')&(contrasts.horizon==3))|contrasts.section.isin(['hold','edf'])]
    emit('primary_contrasts',primary.to_dict('records'))
    q=primary.set_index(['section','panel','left','right','metric'])
    eq=frame('equal_risk').set_index(['panel','target_pct','left','right'])
    calibration=frame('calibration').set_index('arm')
    train=frame('training_manifest').set_index('arm')
    checks=frame('check_groups').set_index(['arm','panel','mode'])
    strata=frame('turn_strata')
    st=strata[strata.horizon==3].set_index(['panel','stratum','arm'])
    history=frame('history_regression')
    assert len(history)==history.matched.sum()==2*n
    turns=read(L/'turn.json')['cuts']
    out=[]
    def p(s):out.append(s+'\n')
    def tab(names,data):
        out.append('|'+names+'|');out.append('|'+'---|'*(names.count('|')+1))
        for z in data:
            assert len(z)==names.count('|')+1,(names,z)
            out.append('|'+'|'.join(map(str,z))+'|')
        out.append('')
    def fig(f,t):
        p(f'![{t}](figures/{f}.png)\n\n{t}。[矢量 PDF](figures/{f}.pdf) · [矢量 SVG](figures/{f}.svg)')
    def decision(z):
        if z.both_risk_ok!=1:return '风险资格不足，吞吐只作描述'
        if z.supported_left_advantage==1:return '同一风险约束下 F 较高'
        if z.supported_right_advantage==1:return '同一风险约束下对手较高'
        return '差异区间包含零或不确定'
    def comp(sec,g,a,m):return q.loc[sec,g,'F',a,m]
    p('# 同一外部航迹库下的波束预测、保持和数据交付')
    p(f'原始 FG-DSRM（F）、GRU（C4-81）和 Chronos-2 LoRA（C7-81）使用相同来源的 16,384 条外库航迹。两个神经模型都用完每条航迹的 81 个锚点，共 1,327,104 个窗口。F 沿用在线路线记忆。神经模型在推理时只访问本机已付费观测，不进行在线外库检索。')
    p(f'**复现与范围。** 9624000 首世界八项验收通过。按缩减后的主对照，在 {n} 对原世界独立实算三方案的 OPEN 和 HIST EDF，共 {12*n:,} 格。F 的 {2*n} 条 HIST EDF 记录均复现历史指纹和数值。只审计该子集，未执行最初提案的 15 方案全矩阵及额外时钟。')
    p('## 主结果')
    p('表中各项均比较 F 与列出的对手。位置和角度为相对误差下降百分比，命中为百分点增量，保持与吞吐为直接差。正值均有利于 F。方括号给出按母种子配对的 95% 区间。')
    tab('场景|对手|3 秒位置下降 %|3 秒角误差下降 %|命中增量 pp|有效保持增量 秒|吞吐增量 Mbps',
        [(g,a,gain(comp('center',g,a,'rmse')),gain(comp('center',g,a,'angle')),delta(comp('center',g,a,'hit_pct'),2),
          delta(comp('hold',g,a,'T')),delta(comp('edf',g,a,'mbps'),2)) for g in PANELS for a in ARMS[1:]])
    for g in PANELS:
        p('### '+g)
        for a in ARMS[1:]:
            z=comp('edf',g,a,'mbps')
            p(f'**F 与 {a}** 的吞吐相对差为 {gain(z)}%，逐母种子胜率为 {fmt(z.win_pct,1)}%。{decision(z)}。最低单机吞吐差为 {delta(comp("edf",g,a,"min_user"),2)} Mbps，闭环超期风险差为 {delta(comp("edf",g,a,"R_pct"))} 个百分点。')
            items=[]
            for sec,m,label in [('center','rmse','位置'),('center','angle','角度'),('center','hit_pct','命中'),('hold','T','有效保持'),
                                ('edf','mbps','吞吐'),('edf','min_user','最低单机吞吐'),('edf','R_pct','闭环风险')]:
                r=comp(sec,g,a,m)
                if r.left_minus_right*(1 if r.prefer=='higher' else -1)<0:items.append(label)
            if items:p(f'{a} 在以下项目的点估计优于 F，包括'+'、'.join(items)+'。区间与资格单独判读。')
            if comp('hold',g,a,'T').left_minus_right*z.left_minus_right<0:
                m,y=edf.loc[g,'F'],edf.loc[g,a]
                p(f'固定观测的有效时间与闭环吞吐方向相反。F 减 {a} 的可服务时间比例差为 {fmt(m.serving_pct-y.serving_pct)} 个百分点，定位间隔 P95 差为 {fmt(m.p95_gap-y.p95_gap)} 秒，失准传输比例差为 {fmt(m.bad_pct-y.bad_pct)} 个百分点，计算时延差为 {fmt(m.delay_ms-y.delay_ms)} ms。')
    p('只有双方通过开发资格，当前场景的闭环超期风险单侧 95% 上界均不超过 1.5%，且吞吐差区间支持时，才判定同一风险约束下的优势。各方案使用各自历史时延，结果包含时钟和调度影响，不能解释为等风险或等时延优势。')
    fig('04_paired','图一　F 相对两种神经模型的配对变化')
    p('## 固定观测下的中心位置与波束命中')
    p(f'每个场景每种方法保留 {n*849:,} 笔签发中心。严格按机号轮询，逐笔核验观测相同。统一使用观测时刻不晚于 170 秒的 {n*803:,} 个起点。三维欧氏误差平方先汇总再开根，平均视线夹角按归一化内积反余弦计算。命中按 32×32 阵列增益损失不超过 3 dB 判断。')
    tab('场景|方法|3 秒 RMSE 米|平均视线夹角 °|3 dB 命中 %|径向绝对误差 米',
        [(g,a,*[fmt(x[k]) for k in ['rmse','angle','hit_pct','radial']]) for g in PANELS for a in ARMS for x in [center.loc[g,a]]])
    p('径向距离变化会影响位置误差，方向变化直接影响波束命中。两种指标可出现相反变化。各时距的完整估计及区间见 [中心表](center_summary.csv)。')
    fig('01_pointing','图二　1、2、3、5、7、10 秒预测，虚线对应预先指定的 3 秒')
    p('## 同一观测日历下的波束保持期限')
    p('每段中心含 21 个半秒节点，按原几何公式在 501 个 20 ms 探针上评分。L 为首次超过 3 dB 损失前的最后通过时刻，起点失败记零，通过全窗记 10 秒。d 从观测时刻起算。有效保持 T 为 min(d,L) 的均值。浪费 U 与超期 O 分别为 L−d 和 d−L 正部的全样本均值。')
    tab('场景|方法|寿命 L 秒|签发 d 秒|有效 T 秒|U 秒|O 秒|正超期 P95 秒|超期 R %|上界 %|零签发 %|截尾 %',
        [(g,a,*[fmt(x[k]) for k in ['mean_L','mean_d','T','U','O','p95_positive_O','R_pct','upper95_pct','zero_pct','capped_pct']]) for g in PANELS for a in ARMS for x in [hold.loc[g,a]]])
    p('超期风险按 d 大于 L 加 10⁻⁸ 秒的事件占比计算，零签发计入分母。T+U 与平均 L、T+O 与平均 d 均已核对。三种方法的期限头和中心都可能不同，差值体现整体方案。')
    p('下表只对已保存的 OPEN 原始签发值做九档重评分。按风险去重，保留最大 T 并剔除受支配点，按相邻支持点插值。重抽时双方重新构造曲线。无包围点记 NA，有效重抽不足 95% 时仅列探索性点估计，不重新选择部署倍率。')
    tab('场景|目标风险 %|对手|F 的 T 秒|对手的 T 秒|ΔT 秒|有效重抽 %|判读',
       [(g,fmt(r,1),a,fmt(z.left_T),fmt(z.right_T),interval(z.estimate_s,z.lo95,z.hi95) if np.isfinite(z.lo95) else fmt(z.estimate_s),
        fmt(z.valid_pct,2),{'CI':'有区间','degenerate':'退化','outside support':'无共同支持','exploratory':'探索性'}[z.status])
        for g in PANELS for r in RISK for a in ARMS[1:] for z in [eq.loc[g,r,'F',a]]])
    fig('02_duration','图三　几何寿命、签发时间、有效保持与风险曲线。只在支持区间内连线')
    p('## 自主 EDF 闭环')
    p('前 16 次初始化，后 833 次由各方案按自身已生效计划的最早到期时间、观测时间、机号选机。过渡期沿用有效旧计划，期限终点始终为观测时刻加 d。没有处理器排队。TDMA 数据轮询与定位独立，最后 46 笔仍参与通信。每场核对 16 机交付总和、定位占用 2.6319 秒和六项时间合计 180 秒。')
    tab('场景|方法|历史时延 ms|总吞吐 Mbps|最低单机 Mbps|满队列容量 Mbps|超期 %|上界 %|失准 %|可服务 %|间隔 P95 秒|尾队列 Mbit',
        [(g,a,*[fmt(x[k]) for k in ['delay_ms','mbps','min_user','capacity_mbps','R_pct','upper95_pct','bad_pct','serving_pct','p95_gap']],fmt(x.tail_bits/1e6,2))
          for g in PANELS for a in ARMS for x in [edf.loc[g,a]]])
    p('吞吐用交付比特除以 180 秒并换算为 Mbps。最低单机先按每个世界的 16 架取最小值，再跨世界平均。失准比例用失准时间除以传输时间，可服务比例用允许服务时间除以可分配的数据时间。间隔列为每世界全部相邻同机定位间隔的 P95 再取均值。每机定位次数、间隔和队列见 [单机账本](edf_by_uav.csv)。')
    fig('03_edf','图四　各自历史时延下的闭环吞吐、最低单机交付与超期风险')
    p('## 训练与资格记录')
    p('外库共 16,384 条 180 秒航迹。每条在 10 至 170 秒每隔两秒取一个锚点，含首尾。各锚点生成一种稀疏历史，至多 16 条观测，三轴训练噪声标准差 0.7 米。回放使用世界原定位误差。两模型读取同一个经过逐字节验证的缓存。F 保持原始机制和冻结参数。')
    p('C4 用两层宽度 64 的 GRU，另加原划分的 1,008 个开发前缀。C7 以过去 15.5 秒插值为 32 点，仅对固定底座的两个输出层做 LoRA，训练四个张量、36,096 个参数。GPU 使用 FP32 和有效批量 32，禁用 TF32，AdamW，梯度上限 1，种子 12072026，保留末轮。神经模型推理禁用检索，历史来源一致仍允许可用信息和计算量不同。')
    tab('模型|步数|轮数|学习率|训练秒数|峰值显存 MiB|校准键数|q 0.05',
        [(a,int(z.steps),int(z.epochs),z.lr,fmt(z.seconds,1),fmt(z.peak_mib,1),int(calibration.loc[a].n),fmt(calibration.loc[a].q05,5))
         for a in ARMS[1:] for z in [train.loc[a]]])
    p('LoRA 末步原始训练权重已保存。初次 GPU 验收未将两侧统一冻结，禁用适配器与底座的最大绝对输出差为 0.00004196 米。核对 170 个冻结参数并统一推理状态后，原八样本 GPU 与 CPU 均严格一致，原四组 FIT 历史在单条 CPU 回放时也严格一致。启用后输出改变。直接从末步恢复训练记录，未追加梯度更新。训练进程中断前未持久化本次 LoRA 显存峰值，表中记 NA。预检探针数值单独保留。')
    p('两项新训练各自校准同一份独立 432 键，F 仍用原参数。TUNE 仅使用 64 对开发世界，九档限期倍率按原规则检验两场景 OPEN 和 EDF 四格 1.2% 风险并优先最大化平均 OPEN T。独立锁定后在另 64 对 CHECK 检查四个风险上界，任何退化或超过 1.5% 的项均不合格。F 沿用旧开发记录。')
    tab('方法|倍率|TUNE|R16 OPEN 上界 %|R16 EDF 上界 %|M8 OPEN 上界 %|M8 EDF 上界 %|CHECK',
        [(a,fmt(lock['scales'][a],2),lock['qualified'][a]['tune_ok'],*[fmt(100*checks.loc[a,g,m].upper95) for g in PANELS for m in ['OPEN','EDF']],lock['qualified'][a]['check_ok']) for a in ARMS])
    p('1 表示通过，0 表示未通过。无论资格结果如何均保留三种方案。C4-R、G、8、32 是范围调整前已完成的训练，不参与本次对照。当前结论无法分离覆盖增加和优化步数增加的贡献。')
    p('## 分层与统计边界')
    p(f'转角统计按未来 3 秒内 20 ms 相邻位移的三维绝对转角求和，任一速度低于 0.5 m/s 的相邻对不计。FIT 在 TEST 前冻结分界 {fmt(turns[0])}° 和 {fmt(turns[1])}°，边界归入高层。分层只用于评分。下表为 3 秒三维位置 RMSE，单位米。')
    labels={'fix1-3':'第 1–3 次','fix4-8':'第 4–8 次','fix9-16':'第 9–16 次','fix17+':'第 17 次起','turn0':'低转角','turn1':'中转角','turn2':'高转角','repeat':'重复航线','aperiodic':'非周期航线'}
    tab('场景|分层|每模型记录数|F|C4-81|C7-81',[(g,labels[b],int(st.loc[g,b,'F']['n']),*[fmt(st.loc[g,b,a].rmse) for a in ARMS])
         for g in PANELS for b in labels if g=='M8' or b not in ('repeat','aperiodic')])
    p(f'每场景按 {n} 个排序后的母种子配对，用随机种子 20261213 同索引重抽 10,000 次。RMSE 每次先合并平方和再开根，T 和风险分别以累计秒数和事件数除以可评数。两侧基本法区间使用重抽偏差的 97.5% 与 2.5% 分位数，风险上界使用 5% 分位数。非有限或极差小于 10⁻¹⁴ 的重抽结果标记不确定，无法计算时记 NA。')
    p('CSV 中差值为左减右，命中和风险用百分点。误差下降按右减左除以右，吞吐增益按左减右除以右。零分母记 NA。胜率按有效母种子计，平局不计胜。区间未作多重校正，仅覆盖本次训练下的世界差异。使用已公开的配对世界，不增加独立确认样本，未并入旧 Holm 检验。')
    p('R16 为 16 架重复任务，M8 为 8 架重复和 8 架非周期任务。6,144 条原 TEST 航迹与外库的 180 秒 float32 三维坐标未发现整轨字节重复，不能排除航线族相似。条件限于 28 GHz、400 MHz、32×32 阵列、650 Mbps 负载和原 AMC。历史时钟由系列继承，未测新机实时部署性能。')
    p('## 可复查资料')
    p('固定提交为 ff5b008、b790d25、7442228、c2b3140，Chronos-2 底座修订 29ec3766。704 个主世界及六个历史计时输入通过哈希核验。首轮默认 CPU 指令路径在第 1 笔中心和第 16 笔输入出现差异。切回 AVX2 后通过原始精度和阈值，两个运行的最大中心偏差为 3.922×10⁻¹¹ 米。C7 附加事件包返回 HTTP 404，按原表的 event_sha 核验实算压缩事件字节通过。最终验签 v5 49/49、v6 128/128。')
    p('可查阅 [复跑说明](REPRODUCE.md)、[指标与配对区间](primary_contrasts.csv)、[全部对照](contrasts.csv)、[逐场索引](results/test_index.csv)、[历史回归](history_regression.csv)、[不确定项与异常](failures.csv)、[资源实耗](results/resources.csv) 和 [执行日志](EXPERIMENT_TRACKER.md)。')
    write(N/'REPORT.md',('\n'.join(out)+'\n').encode())
if __name__=='__main__':
    from main_study import signed_test
    assert signed_test()[1]==read(R/'verified.json')['test_lock']
    assert all(f'ok={i}, bad=0, missing=0' in (N/'freeze_final.txt').read_text() for i in [49,128])
    report()
