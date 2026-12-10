"""Validate and publish the final paired summaries after all raw evidence is present."""
import json
import os
from pathlib import Path
import numpy as np
import pandas as pd
from aggregate_results import HERE,TAB,FIG,CAL,p,tables,closed_tables
from stage_wireless import verify
from stage_e1 import update


def audit():
    base=pd.read_csv(p.D/'module1_closed_loop/world_metrics.csv.gz')
    base=base[(base.group=='all')&(base.calibration=='mixed')]
    sets=[pd.read_csv(TAB/f'{stage}_wireless.csv.gz') for stage in ('E3A','E4','delay')]
    measured=pd.concat(sets,ignore_index=True)
    measured=measured[(measured.delay_s==0)&measured.method.isin(['L0','L1','L8'])].copy()
    measured['arm']=measured.method.map({'L0':p.PS,'L1':p.NAT,'L8':p.STRAT})
    measured.loc[measured.method=='L1','scale']*=p.core.config()['default_width']
    key=['scene','seed','budget','arm','alpha','scale']
    cols=['load_650_mbps','risk_pct','effective_s','capacity_mbps']
    x=measured.drop_duplicates(key).merge(base,on=key,suffixes=('_now','_old'),validate='one_to_one')
    if set(x.method)!=set(['L0','L1','L8']):raise ValueError('归档交集缺少闭环方法')
    summary={}
    for method,rows in x.groupby('method'):
        diffs={k:float(abs(rows[k+'_old']-rows[k+'_now']).max()) for k in cols}
        if max(diffs.values())>1e-9:raise ValueError((method,diffs))
        summary[method]=dict(rows=len(rows),max_abs=diffs)
    checks=json.loads((HERE/'E1/fixed_overlap.json').read_text())
    checks.update(feature_alignment=json.loads((HERE/'state/feature_alignment.json').read_bytes()),closed_loop=summary,E0={s:json.loads((HERE/f'state/smoke_{s}.json').read_text()) for s in ('sim','loop','real')})
    p.jsonwrite(HERE/'consistency_audit.json',checks)
    return checks


def figures(d):
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt
    # Liberation Serif is metrically compatible with Times on Linux.
    plt.rcParams.update({'font.family':'serif','font.serif':['Times New Roman','Liberation Serif','DejaVu Serif'],
                         'font.size':8,'axes.labelsize':8,'legend.fontsize':7,'pdf.fonttype':42})
    FIG.mkdir(exist_ok=True)
    def save(fig,name):
        for ext in ('png','pdf'):
            path=FIG/f'{name}.{ext}';tmp=path.with_suffix('.tmp')
            fig.savefig(tmp,format=ext,dpi=300,bbox_inches='tight');os.replace(tmp,path)
        plt.close(fig)
    def curve(ax,df,x,y):
        for method,b in df.groupby('method'):
            b=b.sort_values(x);ax.plot(b[x],b[y],'.-',lw=.9,ms=4,label=method)
        ax.grid(alpha=.22)
    closed,_=closed_tables()
    from analyze import frontier
    fig,axes=plt.subplots(2,2,figsize=(8,6),layout='constrained')
    for ax,((scene,budget),b) in zip(axes.flat,closed.groupby(['scene','budget'])):
        for method,g in b.groupby('method'):
            points=g.groupby('workpoint')[['risk_pct','load_650_mbps']].mean()
            x,y=points.to_numpy().T;idx=frontier(x,y)
            ax.plot(x[idx],y[idx],'.-',ms=3,lw=.8,label=method)
        ax.set(title=f'{scene} · B = {budget}',xlabel='Geometric overrun (%)',ylabel='Net goodput (Mbps)',xlim=(0,6))
    handles={}
    for ax in axes.flat:handles.update(dict(zip(*reversed(ax.get_legend_handles_labels()))))
    fig.legend(handles.values(),handles.keys(),loc='outside lower center',ncols=5)
    save(fig,'closed_pareto')
    fig,axes=plt.subplots(2,1,figsize=(7.2,5.8),layout='constrained')
    panels=d['real_link'].query("metric=='net_mbps' & subgroup=='all' & cadence_s==3.4 & protocol=='past_days_only'")
    for ax,(scene,g) in zip(axes,panels.groupby('scene')):
        ax.bar(g.method,g['mean']);ax.tick_params(axis='x',rotation=50);ax.set(ylabel='Net goodput (Mbps)',title=scene)
    save(fig,'real_link_goodput')
    fig,axes=plt.subplots(2,1,figsize=(7.2,5.8),layout='constrained')
    for ax,(scene,g) in zip(axes,d['open_nominal'].query("metric=='effective_s' & subgroup=='all' & bank=='past_days_only'").groupby('scene')):
        ax.bar(g.method,g['mean']);ax.tick_params(axis='x',rotation=65);ax.set(ylabel='Effective horizon (s)',title=scene)
    save(fig,'real_horizon')
    fig,axes=plt.subplots(3,2,figsize=(7.5,7.2),layout='constrained')
    for j,metric in enumerate(['load_650_mbps','risk_pct','tx_unlock_pct']):
        for ax,(scene,b) in zip(axes[j],d['budget_nominal'].query('metric==@metric').groupby('scene')):
            curve(ax,b,'budget','mean');ax.set(title=scene,xlabel='Paid fixes per 180 s',ylabel=['Net goodput (Mbps)','Geometric overrun (%)','Transmit-time unlock (%)'][j])
    fig.legend(*axes[0,0].get_legend_handles_labels(),loc='outside lower center',ncols=3)
    save(fig,'budget')
    fig,axes=plt.subplots(1,2,figsize=(7.2,3.4),layout='constrained')
    for ax,(scene,b) in zip(axes,d['open_nominal'].query("metric=='effective_s' & bank=='sim_bank' & subgroup=='all' & scene in ['M8','R16'] & method in ['T0','T7','T8','C10_T7','C11_T8']").groupby('scene')):
        ax.bar(b.method,b['mean']);ax.set(title=scene,ylabel='Effective horizon (s)');ax.tick_params(axis='x',rotation=35)
    save(fig,'source_ablation')
    fig,ax=plt.subplots(figsize=(6.3,3.7),layout='constrained')
    mapping={'C0':'D0','C1':'D1a','C2':'D1b','C4_simtrain':'D4a','C5_simtrain':'D4b','C6':'D5a','C7_simtrain':'D5b','C8':'D6'}
    g=d['center'].query("scene=='R16' & bank=='sim_bank' & subgroup=='all' & metric=='rmse_3s_m'").copy()
    g['label']=g.method.map(mapping)
    points=g.merge(d['cpu_latency'].query("component=='end_to_end'"),on='label',suffixes=('','_timing'))
    for r in points.itertuples():ax.scatter(r.P50,r.mean,s=10+0.03*r.rss_mib,alpha=.7,label=r.method)
    ax.set(xscale='log',xlabel='Single-core CPU P50 including horizon (ms)',ylabel='3 s position RMSE (m)',title='R16 · marker area reflects process RSS')
    ax.legend(loc='upper left',bbox_to_anchor=(1,1));save(fig,'center_accuracy_latency')


def md(frame,cols):
    def fmt(v):
        if pd.isna(v):return '—'
        return f'{v:.4g}' if isinstance(v,(float,np.floating)) else str(v)
    return '\n'.join(['| '+' | '.join(cols)+' |','|'+'---|'*len(cols)]+['| '+' | '.join(map(fmt,r))+' |' for r in frame[cols].itertuples(index=False,name=None)])


def report(d):
    fine=json.loads((TAB/'M8_849_one_percent.json').read_text())
    single=fine['best_single_config_le_one_pct']
    terms=json.loads((HERE/'audit_protocol.json').read_text())['terminology']
    measured_grid=pd.read_csv(TAB/'fine_wireless.csv.gz').groupby(['alpha','scale'],as_index=False).agg(n_seeds=('seed','nunique'),risk_pct=('risk_pct','mean'),net_mbps=('load_650_mbps','mean'))
    if len(measured_grid)!=4 or not (measured_grid.n_seeds==48).all():raise ValueError('M8 加密网格不完整')
    order=[]
    for (scene,delay),rows in d['delay_sensitivity'].query("metric=='load_650_mbps'").groupby(['scene','delay_quantile']):
        ranks=rows.sort_values('mean',ascending=False,kind='stable')
        order.append(f"{scene}、{delay}，净交付从高至低为 "+'、'.join(ranks.method)+'。')
    feasible=('未观察到可行的固定配置。' if single is None else
              f"最佳单一配置为 alpha={single['alpha']:.4g}、scale={single['scale']:.4g}。实测风险 {single['risk_pct']:.4f}%，净吞吐 {single['net_mbps']:.3f} Mbps。")
    sections=['# WCL v6 全量扩展实验','研究对象为'+terms['object']+'。几何超期率统计签发期限超过几何寿命的定位前缀。传输期失锁率以实际发射时长为分母，统计超过 3 dB 指向损失的时长。丢包采用所选 MCS 实际信噪比下的 BLER 估计。',
        '每个仿真母种子或实飞采集日先独立聚合，再按配对单位进行 4,000 次同步重采样。随机种子为 12072026。差值方向为对照减主方案。前沿超出实测覆盖范围时留空，部分重采样无覆盖时采用保守秩界。CSV 含各方法绝对均值与双侧 95% CI、可配对差值及其区间。',
        '## 板块一　中心精度与波束指向',
        'C0 使用 IMM 双源中心，C1 使用 CV-KF，C2 使用无记忆 IMM；C3 分别按固定广播时钟和零观测年龄时钟评分。C10 和 C11 分别移除外库和本机旧圈。C4 为双层 GRU，C5 为带观测掩码和年龄通道的轻量 Transformer；C6、C7 为原始及微调 Chronos-2，C8 为按时间戳逐轴建模的 TabPFN，C9 将 Chronos-2 接入双源位置门控。权重、版本、训练样本与超参数见 [模型清单](model_manifest.json)。',
        'AMOVFLY 的 past_days_only 使用过往日期机队历史航迹库。181 航次中 164 个可使用同机往日航迹。纯跨无人机迁移仅按 past_days_other_uav 解释。LODO 允许其他日期，包含未来日期。IDF 的 No-local 移除整条本机历史分支，中心与期限单边结果分别列于 C11 与 T8。',
        md(d['center'].query("subgroup=='all' & metric=='rmse_3s_m' & ((scene=='R16' & bank=='sim_bank') | (scene=='AMOVFLY' & bank=='past_days_other_uav'))"),['scene','bank','method','mean','lo95','hi95','arm_minus_main','delta_lo95','delta_hi95']),
        '## 板块二　预测指向计划的开环有效保持期',
        '2A 使用共享 C0 中心，2B 使用各方案原生中心。Cheng Margin（移动波束适配版）使用物理半径和阵列角裕度。Zhang BAB-AR（移动波束适配版）首笔回退 Natural KF，第二笔仅用角速度，第三笔起引入角加速度。旧版“领先 Zhang 1 秒以上”结论撤回。开发集宽度从 0 到 1e−14，旧版风险从 0.0694% 跳至 5.9028%，修订版两点均为零。开发集第二笔分层为空，正式评分的订单分层另列。T4、T5a、L5 使用 635 维 v6 动态特征，CQR 按 1,008/432 分组拆分，按来源分层并回退。T5b 仅利用届时已揭晓的反馈更新。U 为未使用的几何可用时间，O 为超出的时间。',
        md(d['open_nominal'].query("scene=='M8' & bank=='sim_bank' & subgroup in ['all','order1','order2','order3plus'] & metric=='effective_s'"),['subgroup','method','mean','lo95','hi95','arm_minus_main']),
        '## 板块三　28 GHz 闭环净交付与实飞链路重放',
        'R16、M8 各含 48 个配对母种子，28 GHz、400 MHz、32×32 UPA，仿真到达业务为 650 Mbps。L2 的原生中心和期限均移除路线记忆。L3/L4 分别保留共享和无记忆原生中心。L5 分列直接分位数与 CQR。L6 采用最大观测年龄选机。L8、L9、L10 分别移除路线残差、整条外库和整条本机历史分支。',
        f'M8、849 笔预算在 1% 等经验风险处的上凸前沿插值为 {fine["empirical_hull_at_one_pct_mbps"]} Mbps。',
        'M8、849 笔预算，在实测风险 ≤1% 约束下，'+feasible,
        md(measured_grid,['alpha','scale','n_seeds','risk_pct','net_mbps']),
        '四个配置均为开发阶段预先固定。落在目标经验风险带外的配置同样列入。',
        '新计划自定位结束后 τ_cpu 生效，旧计划可在原期限内继续传输。下表包含零延迟和该方法实测 P50/P95。另见 [静默空窗扣费账本](tables_csv/charged_ledger.csv)，L0、L7 各自扣除实测耗时。',
        '\n\n'.join(order),
        md(d['delay_sensitivity'].query("metric=='load_650_mbps'"),['scene','delay_quantile','method','mean','arm_minus_main','delta_lo95','delta_hi95']),
        '实飞为轨迹驱动的链路模型重放。采用重采样的 20 ms 位置、同航次共用的模拟阴影衰落、3.4/6.7 s 定位间隔与 40.625 Mbps 单机业务。该口径估算发射期 BLER 和交付吞吐。原始数据未测量 28 GHz 接收端吞吐。',
        md(d['real_link'].query("protocol=='past_days_only' & subgroup=='all' & method=='L0' & metric in ['net_mbps','spectral_efficiency','tx_unlock_pct']"),['scene','cadence_s','metric','mean','lo95','hi95']),
        '## 板块四　定位预算敏感性',
        '每场 180 s，每次定位扣除 3.1 ms 感知空口。预算扫描使用预先固定的前 24 个连续配对母种子。以下为 5% 名义配置；同风险交叉曲线与采样 CI 另见完整明细。',
        md(d['budget_nominal'].query("metric=='load_650_mbps'"),['scene','budget','method','mean','arm_minus_main','delta_lo95','delta_hi95']),
        '## 板块五　单核计算时延与进程内存',
        'GPU 屏蔽，绑单核、库单线程、batch=1。各模型顺序重放，同一配置执行预热后计时。RSS 为进程峰值，含运行库与模型常驻内存。',
        md(d['cpu_latency'].query("component=='end_to_end'"),['label','method','n','mean','P50','P95','P99','max','over20_pct','rss_mib']),
        '### 全部均值、配对差、统计区间与审计',
        '\n'.join(f'- [{name}（{len(df):,} 行）](tables_csv/{name}.csv)' for name,df in d.items()),
        '[冻结结果重叠项核验](consistency_audit.json) · [逐图 PNG 与 PDF](figures_ieee/) · [完整逐评估单元明细](tables_csv/E1/)']
    tmp=HERE/'REPORT.md.tmp';tmp.write_text('\n\n'.join(sections)+'\n');os.replace(tmp,HERE/'REPORT.md')


def main():
    state=json.loads((HERE/'state/progress.json').read_text())
    if not all(s in state['completed_stages'] for s in ('E0','E1','E2','E3','E4','E5')):raise RuntimeError('前置阶段尚未验收')
    if not (HERE/'state/delay_complete.json').is_file():raise RuntimeError('延迟重放尚未验收')
    verify('hash_before_E6.txt')
    update('开始配对统计与重叠项审计',True,stage='E6')
    audit();d=tables()
    if any(v.empty for v in d.values()):raise ValueError('发现空结果表')
    figures(d);report(d)
    p.jsonwrite(TAB/'full_matrix_summary.json',dict(seed=12072026,bootstrap=4000,tables={k:len(v) for k,v in d.items()},figures=sorted(x.name for x in FIG.iterdir())))
    verify('hash_after_E6.txt')
    update('全部统计、图表与最终验签通过，正在提交结果',True,completed_stages=[*state['completed_stages'],'E6'])

if __name__=='__main__':main()
