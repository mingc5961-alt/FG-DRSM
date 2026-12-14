"""Paired cluster bootstrap defined by preregister.json. Inputs are counts per world."""
import numpy as np
import pandas as pd

def weights(n):
    i=np.random.default_rng(20261211).integers(0,n,size=(10000,n))
    return np.vstack([np.ones(n),[np.bincount(v,minlength=n) for v in i]])

def estimate(w,a,b):
    den=w@b
    return np.divide(w@a,den,out=np.full(len(w),np.nan),where=den>0)

def test(x,margin=0,plus=True):
    theta=x[0]
    e=x[1:]-theta
    hi,lo,u,l=np.quantile(e,[.975,.025,.95,.05])
    bad=not np.isfinite(x).all() or np.ptp(x)<1e-14
    count=np.sum(e>=theta-margin if plus else e<=theta-margin)
    return dict(effect=theta,lo95=theta-hi,hi95=theta-lo,lo90=theta-u,upper95=theta-l,
                margin=margin,plus=plus,uncertain=bad,p=1. if bad else (1+count)/10001)

def holm(table):
    a=pd.DataFrame(table).sort_values('p',kind='stable')
    a['adjusted']=np.minimum(1,np.maximum.accumulate(a.p.to_numpy()*np.arange(len(a),0,-1)))
    return a.sort_index()

def primary(data,seeds,out):
    assert len(seeds)==len(set(seeds))==192
    w=weights(len(seeds))
    atoms=[];joint=[];eq=[];interaction=[]
    for panel in ['R16','M8']:
        s={}
        for mode in ['OPEN','EDF','RR']:
            for method in ['F','Q','K','DQ','CQR','KS','CM','ZB']+(['NM'] if mode!='OPEN' else []):
                a=data.query('panel==@panel and method==@method and arm==@mode').set_index('seed').sort_index()
                assert list(a.index)==sorted(seeds)
                s[method,mode]=[estimate(w,a.events,a.issued),estimate(w,a.effective,a.eligible),
                                estimate(w,a.mbps,np.ones(len(a)))]
        for method in ['F','Q']:
            B=[]
            for mode in ['OPEN','EDF']:
                r,t,g=s[method,mode];rk,tk,gk=s['K',mode]
                meta=dict(panel=panel,method=method,mode=mode)
                def atom(label,value,m=0,pos=True):
                    rec=test(value,m,pos)
                    atoms.append(dict(**meta,label=label,**rec))
                    return rec['p']
                B.extend([atom('risk',r,.015,False),atom('risk-K',r-rk,.003,False),
                          atom('duration-K',t-tk) if mode=='OPEN' else atom('throughput-K',g-gk)])
                joint.append(dict(claim='B' if mode=='OPEN' else 'A',panel=panel,method=method,p=max(B)))
                e=test(r-rk,-.003);e['p']=max(e['p'],test(r-rk,.003,False)['p'])
                eq.append(dict(**meta,**e))
                if method=='Q' and mode=='OPEN':
                    rf,tf,_=s['F',mode]
                    joint.append(dict(claim='C',panel=panel,method=method,p=max(*B,
                        atom('risk-F',r-rf,.003,False),atom('duration-F',t-tf,-.05))))
            interaction.append(dict(panel=panel,method=method,**test(g-gk-s[method,'RR'][2]+s['K','RR'][2])))
    joint.sort(key=lambda r:('BAC'.index(r['claim']),r['method'],r['panel']=='M8'))
    for name,df in [('atomic',pd.DataFrame(atoms)),('primary',holm(joint)),('equivalence',holm(eq)),
                    ('schedule_interaction',pd.DataFrame(interaction))]:
        df.to_csv(out/(name+'.csv'),index=False)
