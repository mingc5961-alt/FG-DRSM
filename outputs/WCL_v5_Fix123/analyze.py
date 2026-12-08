from model import *
from pathlib import Path
import json
import itertools
import pandas as pd

TARGETS=[1.,1.5]
NAMES={'old/ps':'PS-DS-Tube','old/blind':'PhysBlind','old/strat':'PhysStrat','smooth/ps':'平滑中心对照'}
def data(seeds):
    parts=[]
    for s in seeds:
        for c in SCENES:
            for b in [433,849]:
                p=OUT/'worlds'/f'{c}-{s}-{b}.csv'
                parts.append(pd.read_csv(p))
                if b==433:parts.append(pd.read_csv(OUT/'sparse_extra'/p.name))
    x=pd.concat(parts,ignore_index=True)
    x['method']=x.center+'/'+x.arm
    assert not x.duplicated(['seed','scene','budget','policy']).any()
    return x
def frontier(x,y):
    # Upper convex envelope of nondominated observed policy points.
    ids=sorted(range(len(x)),key=lambda i:(x[i],-y[i],i)); h=[]; best=-np.inf
    for i in ids:
        if y[i]<=best+1e-12:continue
        best=y[i]
        while len(h)>=2:
            a,b=h[-2:]
            if (y[b]-y[a])*(x[i]-x[b])>(y[i]-y[b])*(x[b]-x[a])+1e-12:break
            h.pop()
        h.append(i)
    return h
def edge(x,y,target):
    h=frontier(x,y)
    for i in h:
        if abs(x[i]-target)<1e-10:return i,i,0.
    for a,b in zip(h,h[1:]):
        if x[a]<target<x[b]:
            return a,b,(target-x[a])/(x[b]-x[a])
    return None
def freeze():
    d=data(DEV)
    work=d[(d.budget==433)&(~d.calibration.isin(['dense','strict_dense']))].groupby(['policy','scene'])[['load_650_mbps','risk_pct']].mean().unstack('scene')
    ok=work.risk_pct.max(axis=1)<=5
    if not ok.any():raise ValueError('No feasible development working point')
    pick=work.load_650_mbps.min(axis=1)[ok].idxmax()
    assert pick==json.loads((OUT/'sparse_lock.json').read_text(encoding='utf8'))['sparse_policy']
    table=d[d.budget==849].groupby(['scene','method','policy'])[['load_650_mbps','risk_pct']].mean().reset_index()
    edges=[]
    for (scene,method),sub in table.groupby(['scene','method']):
        sub=sub.sort_values('policy');x=sub.risk_pct.to_numpy();y=sub.load_650_mbps.to_numpy();names=sub.policy.to_numpy()
        for t in TARGETS:
            z=edge(x,y,t)
            if z is None:continue
            i,j,w=z;edges.append(dict(scene=scene,method=method,target=t,left=names[i],right=names[j],right_weight=float(w),kind='dev_edges'))
            candidates=[]
            for i in np.flatnonzero(x<=t/2):
                for j in np.flatnonzero(x>=t*1.5):
                    ww=(t-x[i])/(x[j]-x[i]);candidates.append(((1-ww)*y[i]+ww*y[j],int(i),int(j),ww))
            if candidates:
                _,i,j,ww=max(candidates);edges.append(dict(scene=scene,method=method,target=t,left=names[i],right=names[j],right_weight=float(ww),kind='wide_edges'))
    config=dict(main_center='historical_unsmoothed',hstar=0,gate='position',chronos=False,
                tube='centered',source_groups=4,cross=True,censor=False,online_aci=False,
                physical_pool='same center, same centroid convention, same R',seed_dev=DEV,seed_validation=TEST,
                sparse_policy=pick,dev_meets_both=bool(work.loc[pick,'load_650_mbps'].min()>=320),edges=edges)
    (OUT/'locked.json').write_text(json.dumps(config,indent=2,ensure_ascii=False),encoding='utf8')
    work.to_csv(OUT/'433_development.csv')
    print('Locked 433:',pick,work.loc[pick].to_dict(),flush=True)
    return config
def interpolate(x,y,target,l,r):
    if l==r:
        return np.where(abs(x[...,l]-target)<1e-9,y[...,l],np.nan)
    a,b=x[...,l],x[...,r]; w=np.divide(target-a,b-a,out=np.full_like(np.asarray(a),np.nan,dtype=float),where=abs(b-a)>1e-12)
    return np.where((w>=-1e-10)&(w<=1+1e-10),(1-w)*y[...,l]+w*y[...,r],np.nan)
def summarize():
    cfg=json.loads((OUT/'locked.json').read_text(encoding='utf8'))
    d=data(TEST); dev=data(DEV)
    rng=np.random.default_rng(12072026); bidx=rng.integers(len(TEST),size=(4000,len(TEST)))
    contrasts=[];pointrows=[];curves=[];transfers=[]
    reg=cfg['edges']
    for scene in SCENES:
        pt={};boot={};trans={}
        for method in NAMES:
            g=d[(d.scene==scene)&(d.budget==849)&(d.method==method)]
            x=g.pivot(index='seed',columns='policy',values='risk_pct').loc[list(TEST)]
            y=g.pivot(index='seed',columns='policy',values='load_650_mbps').loc[x.index,x.columns]
            names=x.columns.tolist();x,y=x.to_numpy(),y.to_numpy()
            xm,ym=x.mean(0),y.mean(0);bx=x[bidx].mean(1);by=y[bidx].mean(1)
            for i in frontier(xm,ym):curves.append(dict(scene=scene,method=method,policy=names[i],risk=xm[i],rate=ym[i]))
            for t in TARGETS:
                for kind in ['dev_edges','wide_edges']:
                    e=next((r for r in reg if (r['scene'],r['method'],r['target'],r['kind'])==(scene,method,t,kind)),None)
                    if e:
                        l,r=names.index(e['left']),names.index(e['right']);w=e['right_weight']
                        rate=(1-w)*y[:,l]+w*y[:,r]
                        transfers.append(dict(scene=scene,method=method,target=t,bracket=kind,
                                              left=e['left'],right=e['right'],left_risk_pct=xm[l],right_risk_pct=xm[r],
                                              frozen_right_weight=w,validation_risk=(1-w)*xm[l]+w*xm[r],validation_rate=rate.mean()))
                        p=float(interpolate(xm,ym,t,l,r)); b=interpolate(bx,by,t,l,r)
                    else:p=np.nan;b=np.full(len(bidx),np.nan)
                    pt[method,t,kind]=p;boot[method,t,kind]=b
                z=edge(xm,ym,t)
                p=np.nan if z is None else (1-z[2])*ym[z[0]]+z[2]*ym[z[1]]
                values=np.full(len(bidx),np.nan)
                for i,(xx,yy) in enumerate(zip(bx,by)):
                    e2=edge(xx,yy,t)
                    if e2:values[i]=(1-e2[2])*yy[e2[0]]+e2[2]*yy[e2[1]]
                pt[method,t,'validation_frontier']=p;boot[method,t,'validation_frontier']=values
                for kind in ['dev_edges','wide_edges','validation_frontier']:
                    pointrows.append(dict(scene=scene,method=method,target=t,analysis=kind,net_mbps=pt[method,t,kind]))
        for t,kind,ref in itertools.product(TARGETS,['dev_edges','wide_edges','validation_frontier'],['old/blind','old/strat','smooth/ps']):
            delta=pt['old/ps',t,kind]-pt[ref,t,kind]
            b=boot['old/ps',t,kind]-boot[ref,t,kind];v=b[np.isfinite(b)]
            lo,hi=np.quantile(v,[.025,.975]) if len(v) else [np.nan,np.nan]
            contrasts.append(dict(scene=scene,target=t,analysis=kind,ref=ref,delta=delta,lo=lo,hi=hi,
                                  valid_boot_pct=100*len(v)/len(b),positive_lower=bool(np.isfinite(delta) and lo>0 and len(v)==len(b))))
    for rows,name in [(pointrows,'risk_points'),(contrasts,'risk_contrasts'),(curves,'frontier'),(transfers,'dev_policy_transfer')]:
        pd.DataFrame(rows).to_csv(OUT/(name+'.csv'),index=False)
    sparse=d[(d.budget==433)&d.policy.eq(cfg['sparse_policy'])].copy()
    fields=['load_650_mbps','risk_pct','zero','local_only','full_fallback','effective_s','loss_pct','service_pct']
    sr=sparse.groupby('scene')[fields].mean()
    for metric in ['load_650_mbps','risk_pct']:
        sr[metric+'_lo']=np.nan
        sr[metric+'_hi']=np.nan
    for scene,sub in sparse.groupby('scene'):
        sr.loc[scene,'worlds_at_both']=int(((sub.load_650_mbps>=320)&(sub.risk_pct<=5)).sum())
        for metric in ['load_650_mbps','risk_pct']:
            vals=sub.set_index('seed').loc[list(TEST),metric].to_numpy()
            sr.loc[scene,[metric+'_lo',metric+'_hi']]=np.quantile(vals[bidx].mean(1),[.025,.975])
    sr['pass_both']=(sr.load_650_mbps>=320)&(sr.risk_pct<=5)
    sr.to_csv(OUT/'433_validation.csv')
    means=d.groupby(['scene','budget','center','arm','alpha','scale','calibration'])[fields].mean().reset_index()
    means.to_csv(OUT/'validation_grid.csv',index=False)
    pd.concat([dev.assign(stage='dev'),d.assign(stage='validation')]).to_csv(OUT/'all_runs.csv',index=False)
    draw(means,pd.DataFrame(curves))
def draw(means,curves):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    f,ax=plt.subplots(1,2,figsize=(10,4),layout='constrained')
    for a,sc in zip(ax,SCENES):
        for m,color,label in [('old/ps','#16776e','Route tube, old center'),('old/blind','#b45f26','Physical, pooled'),('old/strat','#697c9d','Physical, stratified'),('smooth/ps','#8b6596','Route tube, smooth center')]:
            q=curves[(curves.scene==sc)&(curves.method==m)].sort_values('risk');c,arm=m.split('/')
            pts=means[(means.scene==sc)&(means.budget==849)&(means.center==c)&(means.arm==arm)]
            a.scatter(pts.risk_pct,pts.load_650_mbps,s=13,color=color,alpha=.6);a.plot(q.risk,q.rate,color=color,label=label)
        for t in TARGETS:a.axvline(t,ls=':',color='grey',lw=.8)
        a.set(xlabel='Measured first-expiry risk (%)',ylabel='Delivered traffic (Mbps)',title=sc);a.set_xscale('symlog',linthresh=2);a.grid(alpha=.15)
    ax[0].legend(fontsize=7);f.savefig(OUT/'fix1_frontier.png',dpi=180);plt.close(f)
if __name__=='__main__':
    if sys.argv[-1]=='freeze':freeze()
    else:summarize()
