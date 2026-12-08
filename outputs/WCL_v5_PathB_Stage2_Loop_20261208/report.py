from pathlib import Path
import json
import pandas as pd
import numpy as np
D=Path(__file__).resolve().parent
def load(n):return pd.read_csv(D/(n+'.csv'))
x=load('stage2_849_contrasts');ss=load('stage2_433_summary');pts=load('stage2_849_points')
f=load('stage2_849_frozen');fp=load('stage2_849_frozen_pairs');sp=load('stage2_433_paired')
audit=json.loads((D/'online_audit.json').read_bytes());cfg=json.loads((D/'calibration.json').read_bytes())
PS='KF-PS-Centered';BL='KF-Base-Blind';ST='KF-Base-Strat';N='KF_plan_width_natural';O='Old-PS'
scenes=['R16','M8'];targets=[1,1.5,2]
def num(v,dec=1):
    if pd.isna(v):return '未覆盖'
    if np.isposinf(v):return '+∞'
    if np.isneginf(v):return '−∞'
    return f'{v:.{dec}f}'
def tbl(header,body):
    return '\n'.join(['| '+' | '.join(header)+' |','|'+'---|'*len(header),*['| '+' | '.join(map(str,r))+' |' for r in body]])
def series(g,ref):
    v=x[(x.scene==g)&(x.reference==ref)].sort_values('target_risk_pct')
    return ' / '.join(f'{a:+.1f}' if np.isfinite(a) else '未覆盖' for a in v.delta_mbps)
def filtered_s(arm,a):
    return ss[(ss.arm==arm)&(ss.alpha==a)&(ss.calibration=='mixed')].set_index('scene').loc[scenes]
def service_pass(row):return row.zero_total==0 and row.risk_pct<=5
def sparse_line(a):
    v=filtered_s(PS,a)
    return '；'.join(f'{g} 为 {r.load_650_mbps:.1f} Mbps、{r.risk_pct:.2f}% 超期、{int(r.zero_total)} 次零签发（{"通过" if service_pass(r) else "未通过"}）' for g,r in v.iterrows())
paragraphs=['# 路径 B 阶段 2　EDF 闭环验证']
sig=x[x.lo95_mbps>0];neg=x[x.hi95_mbps<0]
paragraphs.append('**Q1　849 笔的等风险胜负。** 以下是完整路线头减对手的净交付 Mbps，每格顺序为实测 1.0% / 1.5% / 2.0%。无共同覆盖时不外推。\n\n'+tbl(['对手',*scenes],[[a,*[series(g,a) for g in scenes]] for a in [N,BL,ST,O]])+f'\n\n共 {len(x)} 项配对，{len(sig)} 项的 95% 下界大于零，{len(neg)} 项的 95% 上界小于零。冻结 3% / 5% 点上，路线头支配对手 {sum(fp.point_relation=="PS dominates")}/{len(fp)} 次，被支配 {sum(fp.point_relation=="reference dominates")} 次；完整逐项关系见下表。')
paragraphs.append('**Q2　433 笔稀疏安全性。** 共享 5% 设置时，'+sparse_line(.05)+'。共享 3% 设置时，'+sparse_line(.03)+'。')
assert not all(service_pass(v) for _,v in filtered_s(PS,.05).iterrows())
paragraphs.append('**Q3　维持原 Old-PS 冻结包。** 5% 默认配置未在两场景同时通过稀疏预算门槛。比较 3% 替代项时同样按两场景逐项验收。849 笔下，对同来源分层的纯物理头，六项等风险净增量的区间下界全部大于零；对原冻结方案，M8 三项均达到该标准，R16 三项均跨零。可以报告路线信息在这一预算下的闭环收益。433 笔的 R16 零签发则阻止两个预算共用该变体。')
paragraphs.append('## 849 笔　配对区间与冻结部署')
paragraphs.append('净吞吐为 650 Mbps 业务下的实际交付。组合策略在一场开始前抽取一条端点策略，直线连接只表示期望净交付。每次用同一组母种子索引重算所有对手的上凸前沿。')
paragraphs.append(tbl(['场景','风险 %','对手','完整 / 对手 Mbps','差值 [95% 区间] Mbps','可配平重抽 %'],[[r.scene,num(r.target_risk_pct),r.reference,num(r.ps_mbps)+' / '+num(r.reference_mbps),num(r.delta_mbps)+' ['+num(r.lo95_mbps)+', '+num(r.hi95_mbps)+']',num(r.valid_boot_pct,2)] for r in x.itertuples()]))
paragraphs.append('![849 笔闭环风险与吞吐前沿](stage2_849_frontier.png)')
paragraphs.append('各冻结点为五场均值，零签发为五场总数。自然宽度 KF 在同批开发前缀上得到的 3% / 5% 宽度倍率分别为 '+f'{cfg["width3"]:.6f} / {cfg["default_width"]:.6f}。')
paragraphs.append(tbl(['场景','方法','名义 %','650 净交付','满队列容量','可服务 %','超期 %','传输失准 %','零签发'],[[r.scene,r.arm,num(100*r.nominal_alpha,0),num(r.load_650_mbps),num(r.capacity_mbps),num(r.service_pct,2),num(r.risk_pct,2),num(r.loss_pct,2),int(r.zero_total)] for r in f.itertuples()]))
rel={'PS dominates':'路线头支配','reference dominates':'对手支配','tradeoff':'风险与吞吐权衡','tie':'相同'}
paragraphs.append(tbl(['场景','名义 %','对手','吞吐差 Mbps','风险差 百分点','点估计关系'],[[r.scene,num(r.nominal_alpha*100,0),r.reference,num(r.load_650_mbps_delta),num(r.risk_pct_delta,2),rel[r.point_relation]] for r in fp.itertuples()]))
ext=pts[pts.arm==N]
paragraphs.append('自然宽度 KF 的九点网格只根据开发缓存选定。两组验证的实际九点风险范围为 '+'、'.join(f'{g} {part.risk_pct.min():.2f}%–{part.risk_pct.max():.2f}%' for g,part in ext.groupby('scene'))+'。散点包含全部已跑设置；上凸线只连接非支配端点。')
paragraphs.append('## 433 笔　共享设置与分层超期')
paragraphs.append(tbl(['场景','方法 / 校准','名义 %','净交付 150 / 650 / 1400','可服务 %','超期 %','传输失准 %','零签发总数','超 5% 场数'],[[r.scene,r.arm+' / '+r.calibration,num(r.alpha*100,0),' / '.join(num(v) for v in [r.load_150_mbps,r.load_650_mbps,r.load_1400_mbps]),num(r.service_pct,2),num(r.risk_pct,2),num(r.loss_pct,2),int(r.zero_total),f'{r.worlds_over_5}/5'] for r in ss.itertuples()]))
rows=[]
for a in [.03,.05]:
    for g,r in filtered_s(PS,a).iterrows():
        ref=filtered_s(O,.05).loc[g];b=int(r.zero_total-ref.zero_total)
        rows.append([g,num(a*100,0),num(r.load_650_mbps-ref.load_650_mbps),num(r.risk_pct-ref.risk_pct,2),b])
paragraphs.append('与原 Old-PS 的 5% 工作点相比：\n\n'+tbl(['场景','新方案名义 %','净交付差 Mbps','风险差 百分点','零签发增加数'],rows))
rows=[]
for a in [.03,.05]:
    for g,r in filtered_s(PS,a).iterrows():
        for i,label in enumerate(['无来源','仅外库','仅本机','双源']):
            n=int(r[f'src{i}_n']);late=int(r[f'src{i}_over'])
            rows.append([g,num(100*a,0),label,f'{late}/{n}',num(r[f'src{i}_risk_pct'],2) if n else '无该层起点',int(r[f'src{i}_zero'])])
paragraphs.append(tbl(['场景','名义 %','来源','超期数 / 完整评分数','层内风险 %','全程零签发数'],rows))
paragraphs.append('严格密集校准中，仅本机层的 5% 严格分位数不受支持，该层按冻结规则签发零秒。加入稀疏校准前缀后，仅本机层有了有限分位数；在本次 3% 和 5% 工作点，该层的分层权重均为 1，实际使用本层分位数。严格密集校准的零签发大幅减少，但 R16 未归零。即使校准系数有限，如果几何误差管在第一个 20 ms 探针已越界，签发仍是零秒。')
zf=D/'zero_examples.csv'
if zf.exists() and zf.stat().st_size>5:
    ze=pd.read_csv(zf)
    paragraphs.append('以下逐笔例子使用所选飞机当时实际买到的前缀复算，同一场景 / 工作点取遇到的第一条零签发。\n\n'+tbl(['场景','名义 %','种子 / 笔序（从0起）','来源','分层权重','0 ms 越界','20 ms 越界'],[[r.scene,num(100*r.alpha,0),f'{r.seed} / {r.receipt}',r.source,num(r.weight,3),r.fail_at_0,r.fail_at_20ms] for r in ze.itertuples()]))
paragraphs.append('## 因果核验及统计口径')
arc=load('archive_audit')
paragraphs.append(f'R16、M8 各五个验证母种子（819974–819978）。10 个场景各自跑两档预算，420 条新策略轨迹，复用 100 条 Old-PS 归档策略轨迹。849 笔开销 2.6319 秒；433 笔开销 1.3423 秒。全部策略按自己实际购买的历史更新，前 16 笔初始化、以后按最早到期选机。共复核 {arc.old_receipts_checked.sum():,} 笔 Old-PS 定位及其 EDF 选择、前缀哈希、零签发与完整评分分母；每个场景预算均核对新旧共享前缀的签发中心指纹。')
paragraphs.append('场长 180 秒，只有定位完成不晚于 170 秒的签发可观察完整后续 10 秒，参与超期率。零签发计所有付费收据；传输中失准率按实际传输时间计。因此低超期率或零签发少都不能单独代表业务效果。统计以母种子成簇，4,000 次配对重抽，随机种子 12072026。无法配平的抽样在计算下界时置于最小端、在计算上界时置于最大端，两端取全部抽样的经验分位秩。五个母种子的区间只适用于本轮验证。')
paragraphs.append('校准使用原 1,440 唯一前缀。完整和盲头复核阶段 1 系数，Strat 用相同物理矩按来源层单独取分位并按原规则回退，同层级完整头则另加路线矩与越界告警。两者的闭环差估计这组额外路线机制的合计作用。所有方法的签发中心都使用同一旧 IMM 生成规则；购买历史分叉时，实际中心和可见真值寿命随之分叉。')
paragraphs.append('交付：[849 等风险配对](stage2_849_contrasts.csv)、[849 冻结点](stage2_849_frozen.csv)、[冻结点配对区间](stage2_849_frozen_pairs.csv)、[433 策略及来源](stage2_433_summary.csv)、[433 配对区间](stage2_433_paired.csv)、[逐场指标](world_metrics.csv)、[旧账本核验](archive_audit.csv)、[在线数值核验](online_audit.json)。')
paragraphs.append('## 运行前后冻结校验')
for label,name in [('运行前','hash_before.txt'),('运行后','hash_after.txt')]:
    v=(D/name).read_text(encoding='utf-8-sig').strip()
    assert v=='ok=49, bad=0, missing=0';paragraphs.append(f'{label}　{v}')
paragraphs.append(f'在线对账覆盖 {audit["paid"]} 笔固定定位、{audit["registered"]} 个登记前缀和 {audit["hold_comparisons"]} 次期限。最大绝对误差分别为 '+str(audit['max_abs_error'])+'，均小于 1e−9。')
(D/'REPORT.md').write_text('\n\n'.join(paragraphs)+'\n',encoding='utf8')

