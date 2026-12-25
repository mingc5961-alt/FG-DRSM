"""E6 paired cluster inference. All risks in percent."""
from base import *
@lru_cache(16)
def weights(n,seed):
    ids=np.random.default_rng(seed).integers(0,n,(10000,n))
    return np.vstack([np.ones(n),np.stack([np.bincount(x,minlength=n) for x in ids])])
def ratio(x,y,f=1.):
    return np.divide(x*f,y,out=np.full_like(x,np.nan,dtype=float),where=y>0)
def metric(rows,seed=20261220):
    w=weights(len(rows),seed)
    keys=['N','T','events','D','L','U','O','zero','available_n','fallback','attempt','matched']
    keep=[k for k in keys if all(k in r and r[k] not in ('',None) for r in rows)]
    z=dict(zip(keep,(w@np.array([[float(r[k]) for k in keep] for r in rows])).T))
    N=z['N']; out=dict(T=ratio(z['T'],N),R=ratio(z['events'],N,100))
    for k in ['L','D','U','O','zero','available_n','fallback','attempt']:
        if k in z:out[k]=ratio(z[k],N,100 if k in ['zero','available_n','fallback','attempt'] else 1)
    if 'matched' in z:out['replacement']=ratio(z['matched'],z['attempt'],100)
    return out
def interval(x):
    z=x[1:]
    out=dict(value=float(x[0]) if np.isfinite(x[0]) else None,lo=None,hi=None,upper=None,uncertain=True)
    if not np.isfinite(x).all() or np.ptp(z)<1e-14:return out
    b,a,c=np.quantile(z,[.975,.025,.05])
    return dict(out,lo=float(2*x[0]-b),hi=float(2*x[0]-a),upper=float(2*x[0]-c),uncertain=False)
def flatten(arr):
    return {k+('' if field=='value' else '_'+field):y for k,x in arr.items() for field,y in interval(x).items()}
def absolute(rows,seed=20261220):
    return dict(n=len(rows),windows=sum(int(r['N']) for r in rows),events=sum(int(r['events']) for r in rows),**flatten(metric(rows,seed)))
def delta(X,Y):
    d=X['T']-Y['T']
    ds=dict(delta_ms=d*1e3,relative_pct=ratio(d,Y['T'],100),risk_pp=X['R']-Y['R'])
    return ds
def pair(a,b):
    return flatten(delta(a,b))
def pc(x):
    if interval(x)['uncertain']:return 1.
    return float((1+np.count_nonzero(np.abs(x[1:]-x[0])>=abs(x[0])))/10001.)
def holm(rows):
    assert len(rows)==6
    runner=0.
    for k,r in enumerate(sorted(rows,key=lambda a:a['p'])):
        runner=max(runner,min(1.,(6-k)*r['p']))
        r['holm']=runner
        r['advantage']=bool(r['eligible'] and r['delta_ms'] is not None and r['delta_ms']>0 and runner<=.05)
def exploratory(rows,by,unit):
    grouped=defaultdict(lambda:defaultdict(dict))
    for r in rows:
        g=tuple(r[k] for k in by);u=r[unit]
        assert u not in grouped[g][r['arm']]
        grouped[g][r['arm']][u]=r
    absrows=[];pairs=[]
    for g,arms in grouped.items():
        meta=dict(zip(by,g));order=sorted(arms['F'])
        dat={}
        for arm in arms:
            assert sorted(arms[arm])==order
            part=[arms[arm][u] for u in order]
            dat[arm]=metric(part)
            absrows.append(dict(**meta,arm=arm,n=len(order),windows=sum(r['N'] for r in part),events=sum(r['events'] for r in part),**flatten(dat[arm])))
            if 'avoided' in part[0]:
                absrows[-1].update({k:sum(r[k] for r in part) for k in ('avoided','introduced','changed')})
        for arm in dat:
            if arm!='F':pairs.append(dict(**meta,contrast='F-'+arm,**pair(dat['F'],dat[arm])))
    return absrows,pairs
