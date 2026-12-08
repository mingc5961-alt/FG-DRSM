"""Build paper tables from the full audited data, including unsupported risk points."""
from common import *
import math,datetime
F=D/'module1_closed_loop';P=D/'module2_fixed_prefix';R=D/'module3_real_flight';L=D/'module4_latency'
def read(f,n):return pd.read_csv(f/(n+'.csv'))
def num(x,places=3):
    if pd.isna(x):return '无支持'
    if x==np.inf:return '+∞'
    if x==-np.inf:return '−∞'
    return f'{x:.{places}f}'
def est(r,prefix='',places=3):
    e,l,h=[r[prefix+k] for k in ('estimate','lo95','hi95')]
    return f'{num(e,places)} [{num(l,places)}, {num(h,places)}]' if pd.notna(e) else '无共同支持'
def table(head,rows):
    return '\n'.join(['| '+' | '.join(head)+' |','|'+'|'.join(['---']*len(head))+'|',*['| '+' | '.join(str(v) for v in r)+' |' for r in rows]])
def paper():
    audit=json.loads((D/'result_audit.json').read_bytes());env=json.loads((D/'runtime_env.json').read_bytes())
    assert (D/'hash_before.txt').read_bytes()==(D/'hash_after.txt').read_bytes()
    sp=read(F,'sparse');eq=read(F,'equal_risk');nom=read(F,'nominal')
    s=sp.query("group=='all'");main=s.query("arm==@PS and calibration=='mixed'")
    c=read(P,'center_metrics');fixed=read(P,'equal_risk');feq=read(R,'equal_risk');fg=read(R,'geometry');fn=read(R,'nominal');lat=read(L,'summary')
    out=['# WCL v6 一次性正式确认实验报告','冻结版本 `WCL-v6-20261208`。正式母种子 821100–821147，48 个配对单位、96 个物理世界、192 个世界与预算组合。历史与 v6 的前后验签分别通过 49/49 和 128/128 项。']
    for _,r in main.iterrows():
        passes=[r[k] for k in ['pass_rank','pass_geometric','pass_risk','pass_throughput']]
        out.append(f"**433 · {r.scene}**　四项门槛通过 {sum(bool(x) for x in passes)}/4。相对 strict_dense 的净交付差 {r.delta_mbps:+.2f} Mbps，95% CI [{r.delta_lo:.2f}, {r.delta_hi:.2f}]。")
    out+=['## I　849 笔闭环确认','每个场景使用全部 48 个种子，每个世界固定 180 秒、650 Mbps 到达负荷、45 个策略工作点。表内为主方案减对手的配对净交付差（Mbps）及 95% CI，每次重抽后重新计算两条上凸前沿。']
    z=eq.query("group=='all' and method!=@PS")
    out.append(table(['场景','对手','1%','1.5%','2%（补充）'],[[g,a,*[est(row,'main_minus_',2) for _,row in v.sort_values('target_pct').iterrows()]] for (g,a),v in z.groupby(['scene','method'])]))
    absolute=eq.query("group=='all' and method==@PS")
    out.append(table(['场景','主方案等风险净交付 Mbps','均值及 95% CI'],[[r.scene,f'{r.target_pct:g}%',est(r,places=2)] for _,r in absolute.iterrows()]))
    rr=eq.query("group=='all' and method==@BLIND and target_pct<2")
    out.append(f"对主对手 KF-Base-Blind，四个预注册主比较中有 {int((rr.main_minus_lo95>0).sum())} 个区间下界大于零。所有不可插值的点保留为空，不跨前沿支撑域外推。区间计算纳入无支持抽样的最保守秩界。")
    out.append('名义工作点分别按经验超期率（%）／净交付（Mbps）／平均签发期限（s）列示。')
    nv=nom.query("group=='all'").pivot_table(index=['scene','arm','alpha'],columns='metric',values='estimate')
    out.append(table(['场景','方案','名义 3%','名义 5%'],[[g,a,*[' / '.join(num(nv.loc[g,a,x][k],2) for k in ('risk_pct','load_650_mbps','mean_hold_s')) for x in (.03,.05)]] for g,a in nv.index.droplevel('alpha').unique()]))
    v=nom.query("scene=='M8' and alpha==0.05 and group!='all' and metric=='risk_pct'")
    out.append(table(['M8 子组','方案','名义 5% 的实际超期率及 CI（%）'],[[r.group,r.arm,est(r)] for _,r in v.iterrows()]))
    safe=read(F,'nominal_paired').query("scene=='M8' and group=='U' and reference==@BLIND and metric=='risk_pct'")
    out.append('M8-U 子组相对 KF-Base-Blind 的实际超期率差（百分点）为 '+'，'.join(f"名义 {r.alpha*100:.0f}% 时 {est(r)}" for _,r in safe.iterrows())+'。区间下界大于零代表该工作点随机机动组风险升高。')
    uv=nom.query("scene=='M8' and group=='U' and alpha==0.05").pivot(index='arm',columns='metric',values='estimate')
    out.append(f"在 M8-U 的名义 5% 点，主方案平均签发 {uv.loc[PS,'mean_hold_s']:.3f} s，对照为 {uv.loc[BLIND,'mean_hold_s']:.3f} s。主方案的实际超期率为 {uv.loc[PS,'risk_pct']:.2f}%，对照为 {uv.loc[BLIND,'risk_pct']:.2f}%。固定名义点上存在明确的风险增加，不能将全场景等风险吞吐增益表述为随机机动子组风险处处无退化。")
    out+=['[来源计数及占比](module1_closed_loop/source_counts.csv) · [全部零签发归因](module1_closed_loop/zero_counts.csv) · [名义点配对差含 M8-U](module1_closed_loop/nominal_paired.csv)','[全部前沿工作点](module1_closed_loop/grid_points.csv) · [等风险绝对值、差及区间](module1_closed_loop/equal_risk.csv) · [名义点和子组表](module1_closed_loop/nominal.csv) · [逐世界来源计数、子组吞吐与误差](module1_closed_loop/world_metrics.csv.gz)','![849 笔前沿](figures/fig1_849_frontier.png)','## II　433 笔稀缺定位确认']
    out.append(table(['场景','方案／校准','净交付 Mbps','超期 %','总零签发／回执','秩坍缩','20 ms 拒签（%）','其他零'],[[r.scene,r.arm+' / '+r.calibration,num(r.net_mbps,2),num(r.risk_pct,2),f'{r.zero}/{r.receipts}',r.rank_collapse,f'{r.geometric_20ms} ({num(r.geometric_20ms_pct)})',r.other_zero] for _,r in s.iterrows()]))
    out.append(table(['场景','秩坍缩 = 0','物理拒签 ≤ 1.5%','场均风险 ≤ 5%','吞吐差 CI 下界 > 0'],[[r.scene,*['通过' if r[k] else '未达标' for k in ('pass_rank','pass_geometric','pass_risk','pass_throughput')]] for _,r in main.iterrows()]))
    for _,r in main.iterrows():
        if not r.pass_throughput:
            out.append(f"{r.scene} 的吞吐判据未达标。48 个配对种子中 {int(r.positive_seeds)} 个增益为正、{int(r.negative_seeds)} 个为负、{int(r.tied_seeds)} 个持平，种子间配对差标准差 {num(r.delta_seed_sd,2)} Mbps。平均增益为正，但其下置信界未越过零。")
    out+=['所有付费笔数均进入零签发分母。仅有完整 10 秒真值的回执进入超期率分母。自然宽度基线无共形秩，其零期限单列。原始回执逐笔包含 4 类来源（0 无、1 仅外库、2 仅本机、3 双源）、中心指纹、签发期限、几何寿命及零签发原因。','[433 分场景与来源表](module1_closed_loop/sparse.csv) · [完整回执分片](module1_closed_loop)','![433 安全指标](figures/fig2_433_safety.png)','## III　固定前缀机制与外部对照','849 固定预约，按 UID 轮询，在第 1、2、3、4、6、8、12、24、40 笔且有完整真值的位置评分。对手配对使用相同前缀。直行、缓弯、急弯以真实 3 秒逐帧累计绝对转角分层，切点取校准集的 20.304° 和 59.337°。']
    cv=c.query("group=='all' and horizon==3 and bend!='all'").pivot(index=['scene','method'],columns='bend',values='rmse_m')
    out.append(table(['场景','中心','直行 RMSE m','缓弯 RMSE m','急弯 RMSE m'],[[g,a,*[num(r[k]) for k in ('straight','moderate','strong')]] for (g,a),r in cv.iterrows()]))
    at=c.query("group=='all' and horizon==3 and bend=='all'").pivot(index='scene',columns='method',values='rmse_m')
    out.append('相同稀疏定位前缀上，关闭双记忆再开启后，3 s 位置 RMSE '+ '，'.join(f"{scene} 从 {num(row['IMM no memory'])} m 变为 {num(row['IMM dual'])} m" for scene,row in at.iterrows())+'。1 Hz Remote ID 使用额外的定位更新，是频率参照。')
    out.append('等风险有效期限差（主方案减对手，秒）。Cheng、Zhang 和 GBDT 沿用开封前的算法，只读取 819970–819973 八份归档面板的 1,440 个去重前缀作拟合。GBDT 名义点为预测的 5% 分位，Cheng 与 Zhang 的名义点索引分别为 22、0。')
    out.append(table(['场景','对手','1%','1.5%','2%','5%'],[[g,a,*[est(row,'main_minus_') for _,row in v.sort_values('target_pct').iterrows()]] for (g,a),v in fixed.query('method!=@PS').groupby(['subgroup','method'])]))
    out+=['[1/2/3 秒中心误差、P90、3 dB 命中与门控](module2_fixed_prefix/center_metrics.csv) · [固定前缀期限及覆盖率](module2_fixed_prefix/equal_risk.csv) · [各方案名义点](module2_fixed_prefix/nominal.csv) · [逐前缀数据](module2_fixed_prefix)','![转弯分层](figures/fig3_turn_angle.png)','## IV　实飞几何证据','AMOVFLY 的 270 个登记航次全部进入事前筛选。原 59 个沿用归档窗口；新增候选取首个达到离地 5 m、连续 180 s、相邻帧间隔 ≤ 0.25 s、位置及速度有限且预测期真值完整的窗口。共纳入 181 个航次、17 个采集日。新增任务纳入 111/197，手动随机纳入 11/14。89 个剔除项均保留在清单中。基站沿用冻结场地 ENU。实飞值以测得的轨迹和指定阵列计算。']
    geo=fg.query("source=='AMOVFLY'").pivot(index=['subgroup','mode'],columns='metric',values='estimate')
    fnom=fn.query("source=='AMOVFLY' and method==@PS").pivot(index=['subgroup','mode'],columns='metric',values='estimate')
    out.append(table(['组','供体协议','3 s 位置误差 m','3 s 指向误差 °','3 dB 命中 %','门控采用 %','名义有效寿命 s','实测超期 %'],[[g,b,*[num(row[k]) for k in ['position_m_3s','angle_deg_3s','beam_pass_pct_3s','gate_adopted_pct']],num(fnom.loc[g,b].effective_s),num(fnom.loc[g,b].risk_pct)] for (g,b),row in geo.iterrows()]))
    mv=fn.query("source=='AMOVFLY' and subgroup=='manual' and method==@PS and metric=='risk_pct'").set_index('mode')
    out.append(f"手动随机组仅 11 航次、5 个采集日。名义 5% 的经验超期率在 LODO 下为 {est(mv.loc['LODO'])}%，仅历史日期下为 {est(mv.loc['past_days_only'])}%，两个点估计都超过 5%。现场可靠性仍应按子组呈现。")
    out.append('原 59 航次同历史供体库对齐的回归比较。下表为主方案减自然宽度基线的几何有效期限差（秒）。区间跨零时，数据不足以声称优胜或统计等效。')
    z=feq.query("source=='AMOVFLY' and subgroup=='original59' and method==@NAT")
    out.append(table(['供体协议','1%','1.5%','2%','5%'],[[b,*[est(row,'main_minus_') for _,row in v.sort_values('target_pct').iterrows()]] for b,v in z.groupby('mode')]))
    natural=z[z['mode']=='sim_bank']
    out.append(f"同历史供体库的四个等风险点中，主方案相对自然宽度基线有 {int((natural.main_minus_lo95>0).sum())} 个配对区间完全为正。")
    out.append('IDF 每份日志冷启动，两圈间保留在线状态，真值不跨缺口插值。主表每天首份合格日志，敏感性表使用全部 18 份。先在每个采集日汇总第二圈可评回执，再对 8 日等权。下列差均为完整模型减关闭本机旧圈分支。')
    day=fn.query("method=='Full minus No-local'")
    out.append(table(['日志集','第二圈指标','配对差与日聚类 CI','差 > 0 天数'],[[r.subgroup,r.metric,est(r),f'{int(r.positive_days)}/8'] for _,r in day.iterrows()]))
    out+=['[270 航次筛选](module3_real_flight/screening.csv) · [供体 ID、日、门控与误差](module3_real_flight/flights.csv) · [几何均值及日聚类 CI](module3_real_flight/geometry.csv) · [全组全臂等风险表](module3_real_flight/equal_risk.csv) · [名义点](module3_real_flight/nominal.csv) · [IDF 逐日配对](module3_real_flight/idf_day_pairs.csv)','![实飞几何期限](figures/fig4_flight.png)','## V　单逻辑核延迟','同一主方案 EDF 回执序列给三个方案重放，覆盖 R16、M8 各三个世界。每臂预热 256 笔，每个新世界重置跟踪状态，累计连续计时 5,094 笔。端到端包含服务调用与计时钩子，分项分位数不相加。']
    v=lat.query("scene=='all' and component in ['total_ms','center_ms','tube_with_kf_ms']")
    out.append(table(['方案','阶段','Mean ms','P50','P95','P99','Max'],[[r.arm,r.component,*[num(r[k]) for k in ('mean','p50','p95','p99','maximum')]] for _,r in v.iterrows()]))
    cpu=next((r['data'] for r in env['cpu']['lscpu'] if r['field']=='Model name:'),'见 runtime_env.json')
    out.append(f"实测机器为 {cpu}，绑定逻辑 CPU {env['affinity'][0]}，三个数值线程环境变量均为 1。Python {env['python'].split()[0]}、NumPy {env['packages'].get('numpy')}。")
    rt=v.query("arm==@PS and component=='total_ms'").iloc[0]
    out.append(f"主方案端到端 P95 和 P99 分别为 {num(rt.p95)} 和 {num(rt.p99)} ms，20 ms 工程门槛分别{'通过' if rt.p95<20 else '未通过'}、{'通过' if rt.p99<20 else '未通过'}。历史 Chronos-2 含第四候选的端到端 P95 为 542.55 ms，在 i5-11300H 上测得 1,056 笔，硬件和测试负载不同。")
    updates=pd.read_csv(L/'updates.csv.gz').query('arm==@PS')
    out.append(f"主方案 {len(updates):,} 次端到端更新中有 {int((updates.total_ms>20).sum())} 次超过 20 ms。P95/P99 达标与个别最慢更新分别报告。")
    per=lat.query("arm==@PS and component=='total_ms' and scene!='all'")
    out.append('分场景端到端 P99 为 '+'，'.join(f"{r.scene} {r.p99:.3f} ms（{'达标' if r.p99<20 else '超出 20 ms'}）" for _,r in per.iterrows())+'。合并 P99 接近 20 ms，不能据此声称留有充足余量。')
    out+=['[完整单核统计](module4_latency/summary.csv) · [逐次计时](module4_latency/updates.csv.gz) · [硬件、软件与数值线程](runtime_env.json)','## 可复核性与解释边界',
        f"共核对 {audit['closed_loop_receipts']:,} 笔闭环回执和 {audit['fixed_prefix_count']:,} 个固定前缀。模拟统计以配对母种子为单位，实飞以采集日为单位。配对 bootstrap 为 4,000 次，随机种子 12072026，双侧 95% 区间。秒级有效期限定义为 min(签发期限, 真实几何寿命)。",
        '仿真外库与校准冻结。AMOVFLY 的 LODO 排除同日所有航次，past_days_only 仅用更早日期，首日为空库。原 59 航次的额外 sim_bank 列复用历史供体，逐中心对齐历史面板。真实航次均为回顾性材料，日聚类区间反映有限采集日的不确定性。',
        '来源可用率描述是否检索到供体，门控采用率描述中心实际选择 local 或 external 的比例。组内有效性应结合期限、实际超期率与等风险区间解释。未登记非劣效界值，不能由区间包含零断言等效。',
        '样本量与推断范围。冻结计划规定 48 个配对母种子，没有为指定最小有意义效应登记事前功效计算。4,704 次闭环策略运行共用这 48 个抽样单位。主结论以预指定的主要对手和风险点为准，表中 95% 区间为逐项区间，多臂多点的联合错误率未经校正。固定前缀上的外部方法验证期限预测；闭环吞吐结论只覆盖实际闭环运行的五种 849 方案和四种 433 方案。',
        '实飞输入使用实测轨迹、冻结的虚拟站位和稀疏观测噪声模型，故结果描述阵列几何重放。手动子组仅有 5 个合格采集日，8 日 IDF 结果来自同一类任务航线。单核更新的多次计时共享机器和工作负载。对其他站位、信道、航线或硬件的外推仍需独立证据。',
        'WCL 录用还取决于贡献的重要性、新颖性和对读者的价值。此报告给出实验效果与不确定度。[IEEE WCL 作者指南](https://www.comsoc.org/publications/journals/ieee-wcl/policies-guidelines)',
        '在正式目录实现并发、缓存与续跑。最初一个 433 分片对相同前缀合并计算，随后用冻结服务对其 mixed 和 strict_dense 各 433 笔逐一复验，EDF 对象、前缀、中心和签发期限完全一致。模型与阈值只读。CPU 毫秒值为本次实测，复跑时受系统调度影响。',
        '[实时进度与最终工作量](实时入口.txt) · [启动验签](hash_before.txt) · [结束验签](hash_after.txt) · [一致性审计](result_audit.json) · [汇总 JSON](paper_tables.json) · [固定前缀与实飞原始数组索引](array_index.json) · [续跑入口](resume.sh)']
    (D/'REPORT.md').write_text('\n\n'.join(out)+'\n')
    paths=[*[(F,k) for k in ['equal_risk','nominal','sparse','grid_points','nominal_paired','source_counts','zero_counts']],*[(P,k) for k in ['equal_risk','nominal','grid','center_metrics']],*[(R,k) for k in ['equal_risk','nominal','grid','flights','geometry','idf_day_pairs','idf_log_pairs','screening']],(L,'summary')]
    data={}
    for dir,name in paths:
        frame=read(dir,name)
        data[f'{dir.name}/{name}']=json.loads(frame.replace({np.inf:'+Infinity',-np.inf:'-Infinity'}).to_json(orient='records',double_precision=15))
    jsonwrite(D/'paper_tables.json',data)
    import gzip
    world=pd.read_csv(F/'world_metrics.csv.gz')
    with (F/'world_metrics.json.gz').open('wb') as stream:
        with gzip.GzipFile(fileobj=stream,mode='wb',mtime=0) as packed:
            packed.write(world.to_json(orient='records',double_precision=15).encode())
    from panels import GRID,PANEL_POLS,wp
    jsonwrite(D/'array_index.json',dict(holds=[p.tag for p in GRID],nolocal=[p.tag for p in PANEL_POLS],prefix_axis='axis 1 in sibling CSV row order, matched by keys',external_width_grid=[str(i) if not np.isfinite(i) else i for i in wp.WIDTH],gbdt_scale_grid=wp.SCALES.tolist(),units='holds in seconds; keys, donors are string arrays'))
if __name__=='__main__':paper()
