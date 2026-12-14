from pathlib import Path
import os
import pandas as pd,numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
P=Path(os.environ['OUT']); S=P.parent/'WCL_supplement_10h'
plt.rcParams.update({'font.size':11,'text.color':'#20354d','axes.labelcolor':'#20354d','xtick.color':'#405672','ytick.color':'#405672','axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.edgecolor':'#bfc9d2','axes.titlelocation':'left','axes.titleweight':'bold'})
colors=['#007E78','#CC562F','#4454AC','#98712C']
x=pd.read_csv(P/'exploratory.csv').query('block=="B1_MAIN"')
fig,a=plt.subplots(1,3,figsize=(12,4.4),layout='constrained')
for ax,k,m,title in zip(a,['effective_s','risk_pp','mbps'],['OPEN','OPEN','EDF'],['OPEN    Effective time (s)','OPEN    Risk (pp)','EDF    Delivery (Mbps)']):
 for j,g in enumerate(['R16','M8']):
  labs=['F-K','F-SL','F-SE','F-DQ','F-CQR']
  y=x[(x.metric==k)&(x['mode']==m)&(x.panel==g)].set_index('contrast').loc[labs]
  ax.errorbar(y.estimate,np.arange(5)[::-1]+.12-.24*j,xerr=[y.estimate-y.low,y.high-y.estimate],color=colors[j],fmt='o' if j==0 else 's',capsize=3,ms=6,label=g)
 ax.set_yticks(range(5),labs[::-1]);ax.axvline(0,color='#8999aa',lw=1);ax.grid(axis='x',alpha=.2);ax.set_title(title,pad=15);ax.set_ylim(-.6,4.6)
a[0].legend(loc="upper left",frameon=True,facecolor="white",edgecolor="#d5e1e9");fig.savefig('contrasts.png',dpi=170);plt.close(fig)
s=pd.read_csv(S/'summary.csv').query('sample=="ALL192" and mode=="EDF"')
d=s.merge(pd.concat([pd.read_csv(S/'matrix.csv'),pd.read_csv(P/'locked_plan/matrix.csv')])[['cell','budget','bank','shift','aperture']],on='cell')
d.to_csv('deployment.csv',index=False)
q=d.query('block in ["B4_BUDGET","B1_MAIN"] and arm in ["F","K","DQ","CQR"]').copy()
q['budget']=q.budget.astype(int)
fig,a=plt.subplots(2,3,figsize=(12,6.8),layout='constrained',sharex=True,sharey='col')
for i,g in enumerate(['R16','M8']):
 for ax,k,title in zip(a[i],['risk_pp','mbps','capacity_mbps'],['Upper 95% risk (%)','Net delivery (Mbps)','Full buffer (Mbps)']):
  for j,arm in enumerate(['F','K','DQ','CQR']):
   r=q[(q.panel==g)&(q.arm==arm)&(q.metric==k)].sort_values('budget')
   assert len(r)==4
   ax.plot(range(4),r.upper if k=='risk_pp' else r.estimate,color=colors[j],marker='os^D'[j],label=arm,lw=2.3 if j==0 else 1.5,ms=5)
  ax.set_xticks(range(4),['433','640','849','1440']);ax.set_title(g+'    '+title,pad=9);ax.grid(axis='y',alpha=.22)
  if k=='risk_pp':ax.axhline(1.5,ls='--',lw=1,color='#303952')
  if i:ax.set_xlabel('Fixes / 180 s')
a[0,0].legend(ncol=2,frameon=False)
fig.savefig('transfer.png',dpi=170);plt.close(fig)
h=pd.read_csv(Path(os.environ['A'])/'all_cells.csv')
h=h.query('budget in [2880,5760] and method in ["F","K","DQ","CQR"] and target_pct==1.5 and schedule=="EDF"')
h.to_csv('history_budgets.csv',index=False)
print(h.query('metric=="mbps"')[['method','panel','budget','effect']])
