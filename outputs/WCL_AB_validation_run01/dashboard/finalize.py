"""Post-completion audit and descriptive figures. Does not change any estimator."""
from pathlib import Path
import os,sys,hashlib,json,csv
D=Path(__file__).resolve().parents[1];os.chdir(D)
sys.path.insert(0,str(D))
os.environ['OPENBLAS_NUM_THREADS']='1'
import numpy as np,pandas as pd
from wcl_inference import weights,test,estimate
from functools import lru_cache
weights=lru_cache(None)(weights)
meta=json.load(open('run_manifest.json'))
assert meta['completed']==56222 and meta['failed']==0
for f,h in json.load(open('freeze.json'))['files'].items():assert hashlib.sha256(Path(f).read_bytes()).hexdigest()==h,f
w=pd.read_csv('per_world.csv.gz',low_memory=False)
d=pd.read_csv('per_day.csv.gz')
cells=pd.read_csv('cell_status.csv')
assert len(cells)==1140 and (cells.done==cells.n_units).all()
tasks=pd.read_csv('tasks.csv',low_memory=False)
allkeys=set(w.task_id)|set(d.task_id)
assert len(w)==53664 and len(d)==2558 and len(allkeys)==56222 and allkeys==set(tasks.task_id)
closed=w[w['mode']=='CLOSED']
assert len(closed)==43008 and closed.opportunities.sum()==45797760
clock=closed[['sensing_s','switch_s','recovery_data_s','no_plan_s','empty_s','active_s']].sum(axis=1)
assert abs(clock-180).max()<1e-6
audit={'tasks':len(allkeys),'configs':len(cells),'test_parents':int(w.seed.nunique()),'max_clock_residual_s':float(abs(clock-180).max()),
 'cpu_h':float((w.cpu_s.sum()+d.cpu_s.sum())/3600),'world_count':len(w),'day_count':len(d),'version':meta['version']}
for key,df in [('world',w),('day',d)]:
 assert (df.events<=df.issued).all() and (df.issued<=df.eligible).all()
 assert (df.groupby('cell_id').cluster_key.nunique()==df.groupby('cell_id').n_units.first()).all()
audit['recovery_misses']=int(closed[closed.block=='RF'].missed.sum())
Path('acceptance.json').write_text(json.dumps(audit,indent=2))
print(audit)
def metric(a,col):
    mat=weights(len(a))
    if col=='risk':return estimate(mat,a.events,a.issued)
    if col=='time':return estimate(mat,a.effective,a.eligible)
    return estimate(mat,a.mbps,np.ones(len(a)))
def results(z,group):
 out=[]
 for k,a in z.groupby(group):
    if not isinstance(k,tuple):k=(k,)
    a=a.sort_values('cluster_key')
    for m,b in a.groupby('method'):
        row=dict(zip(group,k),method=m,n=len(b),cell_id=b.cell_id.iloc[0],issued=b.issued.sum(),events=b.events.sum(),scale=b.scale.iloc[0],
            coverage=b.issued.sum()/b.eligible.sum(),mean_latency_ms=1000*b.delay_s.mean())
        for col in ['risk','time']+(['mbps'] if b['mode'].iloc[0]!='OPEN' else []):
            x=metric(b,col)
            for ref in ['','K','DQ','CQR']:
                base=a[a.method==ref]
                if ref and (base.empty or ref==m):continue
                if ref:assert list(base.cluster_key)==list(b.cluster_key)
                rec=test(x-metric(base,col) if ref else x)
                for label in ('effect','lo95','hi95','upper95','uncertain'):
                    row[col+('_minus_'+ref if ref else '')+'_'+label]=rec[label]
        out.append(row)
 return pd.DataFrame(out)
main=results(w[w.block.isin(['OPEN','DEPLOY','RR_CONTROL'])],['panel','block','schedule'])
main.to_csv('main_comparisons.csv',index=False)
real=results(d[d.block.isin(['REAL_OPEN','REAL_RADIO'])],['panel','bank','cadence_s','mode'])
real.to_csv('flight_comparisons.csv',index=False)
print(real[(real.method=='F')&(real['mode']=='OPEN')&(real.cadence_s==3.4)][['panel','bank','time_minus_K_effect','time_minus_K_lo95','time_minus_K_hi95','risk_effect','risk_upper95']].to_string(index=False))
print(main[(main.schedule=='EDF')&(main.method=='F')][['panel','mbps_minus_DQ_effect','mbps_minus_CQR_effect','risk_upper95']])
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.edgecolor':'#b1bfcc','text.color':'#162d44','axes.labelcolor':'#162d44','xtick.color':'#40566d','ytick.color':'#162d44'})
colors={'F':'#007869','Q':'#c35023','K':'#314f79','CQR':'#77529b','DQ':'#366ca6'}
fig,axes=plt.subplots(2,2,figsize=(10,7))
for j,panel in enumerate(['R16','M8']):
 for i,(s,col,title) in enumerate([('FIXED_PREFIX','time','Same path  /  effective seconds per update'),('EDF','mbps','EDF  /  delivered Mbps')]):
    ax=axes[i,j];a=main[(main.panel==panel)&(main.schedule==s)]
    ax.set_title(panel+'   '+title,loc='left',fontsize=11,fontweight='bold')
    ax.set_axisbelow(True);ax.grid(axis='x',color='#e5ebf0')
    for y,m in enumerate(['DQ','CQR','F','K','Q']):
        v=a[a.method==m].iloc[0];x=v[col+'_effect'];lo=v[col+'_lo95'];hi=v[col+'_hi95']
        ax.plot([lo,hi],[y,y],lw=2,color=colors[m]);ax.scatter([x],[y],s=35,c=colors[m],zorder=3)
        ax.text(hi+(.035 if not i else 7),y,format(x,'.3f' if not i else '.1f'),va='center',fontsize=9)
    ax.set_yticks(range(5),['DQ','CQR','F','K','Q']);ax.set_ylim(4.6,-.6)
    ax.set_xlim((.85,2.39) if not i else (395,705))
fig.subplots_adjust(left=.07,right=.97,top=.86,bottom=.11,wspace=.19,hspace=.36)
fig.text(.04,.94,'Frozen operating points   /   849 updates in 180 s',fontsize=17,weight='bold')
fig.text(.04,.025,'192 paired seeds per panel. Basic 95% cluster bootstrap intervals. Target 1.5%, achieved risks differ.',fontsize=10)
fig.savefig('primary_results.png',dpi=190)
fig,axes=plt.subplots(1,2,figsize=(10,4))
for ax,panel in zip(axes,['R16','M8']):
 z=w[(w.panel==panel)&(w.target_pct==1.5)&(w.schedule=='EDF')&(w.block.isin(['BUDGET','DEPLOY']))&(w.seed<9614048)]
 for m in ['F','K','Q','CQR']:
    v=z[z.method==m].groupby('budget').mbps.mean()
    assert len(v)==6
    ax.plot(range(6),v,'o-',label=m,color=colors[m],lw=2,ms=4)
 ax.set_title(panel,loc='left',weight='bold');ax.grid(axis='y',color='#e5ebf0');ax.set_xticks(range(6),v.index);ax.set_ylim(0,700)
 ax.set_xlabel('Updates per 180 s')
axes[0].set_ylabel('Delivered Mbps');axes[1].legend(ncol=2,frameon=False,loc='lower right')
fig.suptitle('Budget sensitivity   /   48 paired seeds, 650 Mbps offered',weight='bold',fontsize=14)
fig.tight_layout();fig.savefig('budget.png',dpi=190)
