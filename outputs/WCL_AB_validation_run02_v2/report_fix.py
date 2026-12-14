import numpy as np,pandas as pd
import json,os
from pathlib import Path
from functools import lru_cache
D=Path(__file__).parent
@lru_cache(None)
def weights(n):
 draws=np.random.default_rng(20261213).integers(0,n,(10000,n))
 return np.stack([np.ones(n),*[np.bincount(z,minlength=n) for z in draws]])
def stats(x,degenerate=False):
 bad=degenerate or not np.isfinite(x).all() or np.ptp(x)<1e-14
 lo,hi,up=2*x[0]-np.quantile(x[1:],[.975,.025,.05])
 return dict(estimate=x[0],low=lo,high=hi,upper=up,uncertain=int(bad))
def curves(z):
 w=weights(len(z))
 def col(k):return z[k].to_numpy(float)
 def ratio(x,y):return (w@col(x))/(w@col(y))
 out=dict(risk_pp=100*ratio('events','issued'),effective_s=ratio('effective','eligible'))
 if z.iloc[0]['mode']=='TRACE_BOTH':out['link_Mbps']=ratio('bits','duration')/1e6
 elif z.iloc[0]['mode']!='OPEN':
  for k in ('mbps','capacity_mbps','min_user','p5','jain','no_plan_s','tail_bits','bad_s','failed_bits','random_fixes','random_eligible'):
   out[k]=w@col(k)/len(z)
 return out
def report():
 import matplotlib
 matplotlib.use('Agg')
 import matplotlib.pyplot as plt
 d=pd.read_csv(D/'evaluation.csv',keep_default_na=False,low_memory=False,dtype={'unit':str})
 d=d.sort_values('unit');checks=pd.read_csv(D/'eligibility.csv')
 passed={r.scale_key:bool(r.tune_ok and r.check_ok) for r in checks.itertuples()}
 tests=pd.read_csv(D/'inference/joint.csv')
 effects=[];contrast=[];schedules=[];days=[];leave=[];sources=[]
 for k,z in d.groupby('cell'):
  m=z.iloc[0]
  meta={x:m[x] for x in ('cell','block','panel','arm','mode','bank','budget','cadence','aperture','scale_key','scale')}
  meta.update(n=len(z),qualified=passed.get(m.scale_key,'old'))
  for name,x in curves(z).items():effects.append(dict(meta,metric=name,**stats(x)))
  sources.append(dict(meta,**{x:pd.to_numeric(z[x],errors='coerce').sum()/z.opportunities.sum() for x in d if x.startswith(('center_','nonzero_','positive_'))}))
  if m['mode']=='TRACE_BOTH':
   for day in z.unit:
    cut=z[z.unit!=day]
    leave.append(dict(meta,removed_day=day,risk_pp=100*cut.events.sum()/cut.issued.sum(),effective_s=cut.effective.sum()/cut.eligible.sum(),link_Mbps=pd.to_numeric(cut.bits).sum()/pd.to_numeric(cut.duration).sum()/1e6))
 main=d[d.block=='B1_MAIN']
 for key,z in d.groupby(['block','panel','mode','budget','bank','cadence','aperture','shift','clock']):
  ref=z[z.arm=='F']
  if ref.empty:continue
  for arm,b in z.groupby('arm'):
   if arm=='F':continue
   assert list(ref.unit)==list(b.unit)
   a1,a2=curves(ref),curves(b)
   for metric in a1:
    x,y=a1[metric],a2[metric]
    contrast.append(dict(block=key[0],panel=key[1],mode=key[2],reference=ref.cell.iloc[0],other=b.cell.iloc[0],contrast='F-'+arm,n=len(b),metric=metric,**stats(x-y,metric=='risk_pp' and (np.ptp(x)<1e-14 or np.ptp(y)<1e-14))))
   if key[2]=='TRACE_BOTH':
    for (_,x),(_,y) in zip(ref.iterrows(),b.iterrows()):
     days.append(dict(panel=key[1],day=x.unit,bank=x.bank,cadence=x.cadence,contrast='F-'+arm,dT=x.effective/x.eligible-y.effective/y.eligible,dR_pp=100*(x.events/x.issued-y.events/y.issued),dG=x.mbps-y.mbps))
 for g in ('R16','M8'):
  def rate(arm,mode):
   z=d[(d.panel==g)&(d.arm==arm)&(d['mode']==mode)&d.block.isin(['B1_MAIN','B3_CROSS'])]
   assert len(z)==192
   return curves(z)['mbps']
  ff,kk,kf,fk,fr,kr=[rate(*v) for v in [('F','EDF'),('K','EDF'),('K','REPLAY_F'),('F','REPLAY_K'),('F','RR'),('K','RR')]]
  for name,x in [('native',ff-kk),('RR',fr-kr),('interaction',ff-kk-fr+kr),('fixed_sF',ff-kf),('fixed_sK',fk-kk),('fixed_F',ff-fk),('fixed_K',kf-kk)]:
   schedules.append(dict(panel=g,comparison=name,**stats(x)))
 for label,data in [('cells',effects),('exploratory',contrast),('schedule',schedules),('by_day',days),('leave_day',leave),('sources',sources)]:pd.DataFrame(data).to_csv(D/(label+'.csv'),index=False)
 d[d['mode']=='TRACE_BOTH'].to_csv(D/'per_day.csv',index=False)
 d[d['mode']!='TRACE_BOTH'].to_csv(D/'per_world.csv',index=False)
 pd.DataFrame(columns=['task_id','selection']).to_csv(D/'conditional.csv',index=False)
 fig,axes=plt.subplots(2,2,figsize=(11,7),layout='constrained')
 for row,g in enumerate(('R16','M8')):
  sub=d[(d.panel==g)&(d['mode']=='EDF')&d.block.isin(['B1_MAIN','B4_BUDGET'])]
  for arm in ['F','K','DQ','CQR']:
   z=sub[sub.arm==arm].groupby('budget').agg({'mbps':'mean','events':'sum','issued':'sum'});z.index=z.index.astype(int);z=z.sort_index()
   for ax,y in zip(axes[row],[z.mbps,100*z.events/z.issued]):ax.plot(z.index,y,'o-',label=arm)
  for ax,detail in zip(axes[row],['Net delivery (Mbps)','Overrun risk (%)']):
   ax.set(title=g+'   '+detail,xlabel='Localization budget',xticks=[433,640,849,1440]);ax.grid(alpha=.2)
  axes[row,1].axhline(1.5,color='gray',ls='--')
 axes[0,0].legend(ncol=2);fig.savefig(D/'budget.png',dpi=180);plt.close(fig)
 summary=['# FG-DSRM 追加验证报告','',f"冻结版本 `{tests.version.iloc[0]}`。主确认每场景 192 个母种子，机制诊断前 48 对。逐任务验收见 accepted.json。",'','## 主确认','','|场景|假设|资格|Holm p|判定|','|---|---|---|---:|---|']
 atoms=pd.read_csv(D/'inference/atomic.csv')
 for r in tests.itertuples():
  x=atoms[(atoms.scene==r.scene)&(atoms.test==r.test)]
  verdict='通过' if r.confirmed else ('不确定' if x.uncertain.any() else '未通过')
  summary.append(f"|{r.scene}|{r.test}|{'合格' if r.dev_ok else '未达标'}|{r.holm:.5g}|{verdict}|")
 summary.extend(['','B 检验共同历史上的可用时间和风险，A 还要求独立 EDF 净交付改善。T 和 R 分别检验相对单源的时间增量和有限时间代价下的风险下降。未通过不等于反向结论成立。','','## 部署与最差用户',''])
 for g in ('R16','M8'):
  z=pd.DataFrame(contrast);z=z[(z.block=='B1_MAIN')&(z.panel==g)&(z['mode']=='EDF')&(z.contrast=='F-K')]
  summary.append('### '+g)
  for k,label in [('mbps','净交付'),('capacity_mbps','满缓冲容量'),('min_user','世界内最低单机吞吐')]:
   v=z[z.metric==k].iloc[0];summary.append(f"- {label} F−K 为 {v.estimate:.3f} Mbps，配对 95% 区间 [{v.low:.3f}, {v.high:.3f}]。")
 summary.extend(['','交叉回放见 schedule.csv，不能将交互差解释为因果份额。功效模拟见 power.csv。','', '## 证据边界','','1.5% 为计划超期目标。实飞部分是基于轨迹日志的链路模拟，不能视为实测无线吞吐。AMOV 有 17 个采集日，IDF 有 8 日，按日结果及去一日敏感性见 by_day.csv 和 leave_day.csv。','', 'tree_effects.csv 为 120 行未校正探索性比较。0 组仅表示期限头不直接读取记忆，中心仍可含双源。DQ 和 CQR 共用对应树。','', '旧 64 项复现逐笔一致。旧量化纠错九个倍率无变化。预算图仅展示本次版本，849 次为 192 对，其余预算为前 48 对。','', '![预算与迁移](budget.png)'])
 (D/'REPORT.md').write_text('\n'.join(summary)+'\n')
