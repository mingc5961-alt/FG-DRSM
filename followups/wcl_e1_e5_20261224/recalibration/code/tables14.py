"""Paired by physical seed. All risks here in percent, risk contrasts in percentage points."""
from pathlib import Path
from functools import lru_cache
import math, json, csv
import numpy as np
import pandas as pd
from v2_common import table,read
@lru_cache(12)
def boot(n,seed):
    rng=np.random.default_rng(seed)
    idx=rng.integers(0,n,(10000,n))
    w=np.stack([np.bincount(x,minlength=n) for x in idx])
    return np.vstack([np.ones(n),w])
def ratio(w,x,d):
    denom=w@np.asarray(d,dtype=float)
    return np.divide(w@np.asarray(x,dtype=float),denom,out=np.full(len(w),np.nan),where=denom>0)
def interval(x):
    if not np.isfinite(x).all() or np.ptp(x[1:])<1e-14:
        return dict(value=x[0] if np.isfinite(x[0]) else None,lo95=None,hi95=None,upper95=None,uncertain=1)
    hi,lo,tail=np.quantile(x[1:]-x[0],[.975,.025,.05])
    return dict(value=x[0],lo95=x[0]-hi,hi95=x[0]-lo,upper95=x[0]-tail,uncertain=0)
def pvalue(x,threshold=0.,more=True):
    if interval(x)['uncertain']:return 1.
    err=x[1:]-x[0]
    return (1+np.sum(err>=x[0]-threshold if more else err<=x[0]-threshold))/len(x)
def rows_for(group,w):
    ratio1=lambda col:ratio(w,group[col],np.ones(len(group)))
    out={'R_pct':100*ratio(w,group.events,group.issued),
         'T_s':ratio(w,group.effective,group.eligible)}
    if group['mode'].iloc[0]=='EDF':
        out.update(G_Mbps=ratio1('mbps'),full_Mbps=ratio1('capacity'),min_user_Mbps=ratio1('min_user'),
                   active_misaligned_pct=100*ratio(w,group.bad,group.active))
    elif 'changed' in group.columns:
        out.update(d_s=ratio(w,group.mean_d_sum,group.issued),
                   changed_pct=100*ratio(w,group.changed,group.issued),
                   prevented_by_F_pct=100*ratio(w,group.prevented_by_F,group.issued),
                   introduced_by_F_pct=100*ratio(w,group.introduced_by_F,group.issued),
                   shorter_F_pct=100*ratio(w,group.shorter_F,group.issued))
    return out
def report(dest,phase):
    dest=Path(dest);df=pd.read_csv(dest/(phase+'.csv'),keep_default_na=False)
    design=read(dest/'design.json')
    seed=20261213 if phase=='check' else 20261220
    absolute=[];paired=[];gate={};data={}
    keys=['panel','budget','bank','mode','subset']
    if phase=='test':gate=read(dest/'check.lock.json')['passed']
    for key,z in df.groupby(keys,sort=True):
        panel,budget,bank,mode,subset=key
        group=dict(zip(keys,key))
        n=64 if phase=='check' else design['n'] if phase=='test' else 192 if bank=='NATIVE' else 48
        start=9623200 if phase=='check' else design['first'] if phase=='test' else 9624000
        common=np.arange(start,start+n)
        w=boot(n,seed)
        cur={}
        for arm,a in z.groupby('arm'):
            a=a.sort_values('seed')
            assert np.array_equal(a.seed.to_numpy(),common)
            vals=rows_for(a,w)
            data[panel,budget,bank,mode,subset,arm]=cur[arm]=vals
            for metric,x in vals.items():
                info=interval(x)
                name=f'{budget}:{arm}'
                if metric=='R_pct' and phase=='check':
                    gate.setdefault(name,True)
                    gate[name]=bool(gate[name] and not info['uncertain'] and info['upper95']<=1.5)
                absolute.append(dict(**group,arm=arm,n_seeds=n,n_windows=int(a.issued.sum()),
                                     alpha=float(a.alpha.iloc[0]),metric=metric,**info))
        pairs=[('F',a) for a in cur if a!='F' and 'F' in cur]
        if 'MIX' in cur and 'DENSE' in cur:pairs.append(('MIX','DENSE'))
        for left,right in pairs:
            for metric,x in cur[left].items():
                if metric in ('changed_pct','shorter_F_pct','prevented_by_F_pct','introduced_by_F_pct'):continue
                paired.append(dict(**group,left=left,right=right,n_seeds=n,metric=metric,
                                   **interval(x-cur[right][metric])))
    if phase!='fixed':
        for x in absolute:x['check_pass']=gate[f"{x['budget']}:{x['arm']}"]
        for x in paired:x['both_check_pass']=all(gate[f"{x['budget']}:{x[k]}"] for k in ['left','right'])
    table(dest/(phase+'-summary.csv'),absolute)
    if paired:table(dest/(phase+'-pairs.csv'),paired)
    if phase=='test':
        # A fixed four-member family. Missing/ineligible arms retain their places with p=1.
        out=[]
        for panel in ('R16','M8'):
            for a in ('COV','SEL'):
                z=dict(panel=panel,contrast='F-'+a,p=1.,check_pass=0)
                if all(gate.get('849:'+k,False) for k in ('F',a)):
                    z['check_pass']=1
                    vals=[]
                    for mode in ('OPEN','EDF'):
                        l,r=[data[panel,849,'NATIVE',mode,'all',k] for k in ('F',a)]
                        metric='T_s' if mode=='OPEN' else 'G_Mbps'
                        vals.extend([pvalue(l['R_pct'],1.5,False),pvalue(r['R_pct'],1.5,False),
                             pvalue(l['R_pct']-r['R_pct'],.30,False),pvalue(l[metric]-r[metric])])
                    z['p']=float(max(vals))
                out.append(z)
        run=0.
        for i,t in enumerate(sorted(out,key=lambda r:r['p'])):
            run=max(run,min(1.,t['p']*(len(out)-i)))
            t.update(holm=run,pass_at_05=int(run<=.05))
        table(dest/'test-joint.csv',out)
    return gate

