from binding import *
import stress
from heads import Head,lifetime,duration,physical
from ledger import account
from collections import deque
from engine import angles
from functools import lru_cache
from fixed_replay import ORIG_WINS
import joblib
@lru_cache(1)
def trees():return joblib.load(D/'fit/trees.joblib')
@lru_cache(None)
def lat(method):return np.load(D/'latency'/(method+'.npz'))['ms']/1000
def delay_profile(method,mode,n,seed):
    if mode in ('ZERO','NA'):return np.zeros(n)
    if mode=='NEW_P95':return np.full(n,float(method))
    a=lat(method)
    if mode in ('P95','P99'):return np.full(n,np.percentile(a,int(mode[1:])))
    if mode=='FIFO':
        offset=np.random.default_rng([20261211,seed]).integers(len(a))
        return a[(offset+np.arange(n))%len(a)]
    raise ValueError(mode)
def reset_bank():
    p.m.legacy.old_bank,p.rc.public_bank=SIM_BANK
    p.m.legacy.source.query=p.panel.published_query
    p.rc.external_packet=p.panel.published_packet
    p.panel.wins=ORIG_WINS;p.panel.logs=ORIG_LOGS
def empty_bank():
    p.panel.wins={}
    p.panel.swap_bank('AMOVFLY','2000-01-01',True)

def choose_pair(w,svc,u,plan,aperture):
    if aperture!='ADAPT_CODEBOOK':return tuple(map(int,aperture.split('x')))
    radio=p.closed.Radio(w.cfg);radio.threshold-=5
    mu,var=svc.tracks[u].kf_result
    aim=angles(plan)
    sigma=np.sqrt(var)
    samples=np.concatenate([mu[None]+s*sigma[:,None]*np.eye(3)[k] for s in [-1.,1.] for k in range(3)]).reshape(6,21,3)
    def value(pair):
        snr=radio.snr(plan,aim,pair)
        mcs=np.searchsorted(radio.threshold,snr,side='right').clip(1,len(radio.se))-1
        return radio.goodput(radio.snr(samples,aim,pair),mcs)[0].mean()
    return max([(32,32),(16,32),(16,16)],key=value)
def summary(life,h,eligible):
    return dict(events=int(np.count_nonzero(h>life+1e-8)),issued=len(h),eligible=eligible,zero=int((h==0).sum()),
                effective=float(np.minimum(h,life).sum()),capped=int((life==10).sum()))
def run(r,seed,scale,save=False,with_trees=True):
    reset_bank()
    if r['bank']=='NO_BANK':empty_bank()
    elif r['bank'] in ('FORK_OK96','FORK_BAD96'):stress.install(r['bank'],0)
    elif r['bank'] not in ('NATIVE','FAMILY_HOLD','WRONG_FAMILY','SAME96','BALANCED96'):raise NotImplementedError(r['bank'])

    import copy
    w=copy.copy(r['world']) if 'world' in r else world_for(r['panel'],seed)
    if r['shift']=='TURN_SHIFT':w.positions=w.positions.copy()
    stress.shift_world(w,r['shift'])
    radio=p.closed.Radio(w.cfg);radio.threshold-=5
    active=[None]*16;blocked=[];lost=0
    fam=r.get('families')
    for v in (w.positions,w.noise,w.shadows,w.velocities):v.flags.writeable=False
    starts=r.get('starts');b=len(starts) if starts is not None else int(r['budget']);method=r['method'];schedule=r['schedule']
    delays=np.full(b,r['seconds'],dtype=float) if 'seconds' in r else delay_profile(method,r['delay'],b,seed)
    if r['variant'] in ('PLAN_CAL','ANCHOR_JOINTCAL'):
        if r['variant']=='PLAN_CAL':scale*=json.loads((D/'formula.json').read_bytes())[r['variant']]
        if r['variant']=='PLAN_CAL':r=dict(r,variant='BASE')
    svc=Head(r,scale,trees() if method in ('DQ','CQR') else None)
    records=[];extra=[];pairs=[];pending=deque()
    expires=np.zeros(16);origin=np.zeros(16);free=0.;wait=[]
    for j,start in enumerate(sensing_starts(b) if starts is None else starts):
        while pending and pending[0][0]<=start+1e-12:
            _,u,q=pending.popleft();expires[u]=q.end+q.hold;origin[u]=q.end;active[u]=q
        u=j%16 if schedule!='EDF' or j<16 else int(np.lexsort((np.arange(16),origin,expires))[0])
        if 'sequence' in r:
            u,t0=r['sequence'][j];assert abs(start+p.closed.COST-t0)<1e-12
        t=start+p.closed.COST
        if r['pilot']=='COUPLED' and not stress.quality(w,u,start,active[u],radio):
            lost+=1;active[u]=None;expires[u]=0
            blocked.append((t,min(180.,t+float(r['recovery_ms'])/1000)))
            records.append((u,t,None,0.));pairs.append((32,32));wait.append(0.)
            extra.append(dict(uid=u,t=t,recovery=True));continue
        if fam is not None:
            mode='BALANCED96' if fam['random'][u] else r['bank']
            stress.install(mode,0 if mode=='BALANCED96' else fam['labels'][u])

        o=w.observe(u,t);q=svc.buy(u,o)
        svc.extra.update(random=w.groups[u]==engine.GROUPS[5],input_sha=hashlib.sha256(np.asarray([u,t,*o.position,*o.covariance.ravel()],dtype='<f8').tobytes()).hexdigest())
        pair=choose_pair(w,svc,u,q.center,r['aperture'])
        wait.append(max(0,free-t) if r['delay']=='FIFO' else 0.)
        delays[j]+=wait[-1];free=t+delays[j]
        pending.append((free,u,q));records.append((u,t,q,q.hold));pairs.append(pair)
        extra.append(dict(svc.extra,uid=u,t=t,d=q.hold,delay=delays[j],queue=wait[-1],pair=pair,
                          center=p.closed.signature(q.center)))
    assert len(records)==b
    n=sum(t<=170 for u,t,q,h in records)
    token=hashlib.sha256((''.join(e['center'] for e in extra)+str(pairs)).encode()).hexdigest()
    reuse=r.get('lifetimes',{})
    life=reuse.get(token,np.full(n,np.nan))
    for pair in (set(pairs) if token not in reuse else []):
        ix=[j for j in range(n) if pairs[j]==pair and records[j][2] is not None]
        for k in range(0,len(ix),256):
            idx=ix[k:k+256]
            rec=[records[j] for j in idx]
            actual=np.stack([p.truth(w,u,t,np.arange(501)*.02) for u,t,q,h in rec])
            life[idx]=lifetime(np.stack([q.center for u,t,q,h in rec]),actual,pair)
    reuse[token]=life
    for e,l in zip(extra,life):
        if np.isfinite(l):e['L']=l
    a=summary(life[np.isfinite(life)],np.array([h for u,t,q,h in records[:n] if q is not None]),n)
    a.update(missed=lost,returned=b-lost)
    a.update(seed=seed,opportunities=b,censored=b-n,initial=16,delay_s=delays.mean(),wait_s=np.mean(wait),
             fallback=sum(bool(e.get('fallback')) for e in extra),mbps=0.)
    slots=None
    if r['mode']=='CLOSED':
        g,slots=account(w,records,seed,delays,pairs,r,save,blocked)
        a.update(g)
        if save and r.get('diagonal',False) and not lost and r['aperture']=='32x32' and r['amc']=='ARCHIVE' and r['load_mbps']=='650' and r['delay']!='FIFO':
            from latency_replay import score
            old=score(w,records,seed,delays[0],'old')
            np.testing.assert_allclose(old['load_650_mbps'],a['mbps'],rtol=0,atol=1e-6)
    return a,extra,slots
