from common import *
import multiprocessing as mp
from collections import defaultdict
from scene_assignment import assign
from types import FunctionType
import engine
F=D/'module1_closed_loop'
CACHE=F/'world_cache'
CACHE.mkdir(exist_ok=True)
# Only redirect physical cache storage. Generate with the exact signed engine function.
world_for=FunctionType(engine.world_for.__wrapped__.__code__,dict(vars(engine),__file__=str(F/'engine.py')))
def zero_reason(p,c,plan,obs,mu,var,src,hold):
    if hold: return ''
    if p.arm==NAT: return 'natural_width_zero'
    if p.arm==OLD:
        q0,q1,w=cg.settings()['old','ps',p.alpha,src,p.calibration]
        A,P,S=cg.moments(c,plan,obs.covariance,True)
    else:
        q0,q1,w=core.config()['coeff'][p.calibration][p.arm][str(p.alpha)][src]
        if w and q1 is None:return 'rank_collapse'
        A,P,S=core.matrices(c,plan,obs.covariance,mu,var,p.arm==PS)
    M=(1-w)*q0*q0*P
    if w: M+=w*q1*q1*(S if p.arm in (PS,OLD) else P)
    root=core.m4.matrix_fn(A+M,lambda v:np.sqrt(np.maximum(v,0)))
    start,first=core.m4._outside(np.zeros((2,2)),np.stack([root[0],.96*root[0]+.04*root[1]]))
    return 'anchor_outside' if start else 'geometric_20ms' if first else 'scaled_or_other'
def run_world(scene,seed,budget,world):
    path=F/f'{scene}-{seed}-{budget}.csv'
    if path.exists():return
    pol=policies(budget)
    assert len(set(pol))==len(pol)==(45 if budget==849 else 4)
    services=[load_service(budget) for _ in pol]
    for service,p in zip(services,pol):
        if p.arm==PS:service.policy=p
    states=[[None]*16 for _ in pol]
    exp=np.zeros((len(pol),16));origin=exp.copy()
    ledgers=[];logs=[[] for _ in pol]
    for _ in pol:
        e=closed.Engine.__new__(closed.Engine);e.world=world;e.radio=closed.Radio(world.cfg);e.radio.threshold-=5.;e.records=[];ledgers.append(e)
    group=['U' if r['motion_type']==5 else 'R' for r in assign(seed,seed-821100,'all_regular' if scene=='R16' else 'mixed_balanced')]
    for j,tick in enumerate(closed.calendar(budget)):
        t=float(closed.SLOTS[tick]+closed.COST)
        actions=[j]*len(pol) if j<16 else np.lexsort((np.broadcast_to(np.arange(16),exp.shape),origin,exp),axis=1)[:,0]
        buckets=defaultdict(list)
        for k,u in enumerate(actions):buckets[int(u),states[k][u]].append(k)
        for (u,prev),ks in buckets.items():
            obs=world.observe(u,t)
            track=prev.fork() if prev else ReceiptTrack()
            first=next((k for k in ks if pol[k].arm==PS),None)
            if first is not None:
                svc=services[first];svc.tracks[u]=track
                issue=svc.buy(u,obs)
            else:
                track.update_kf(t,obs.position);track.paid(obs,True,False,True)
            (plan,_),choice,c=track.result;mu,var=track.kf_result
            src=core.group(c);sig=closed.signature(plan)
            nk=[k for k in ks if pol[k].arm not in (OLD,PS)]
            hs=dict(zip(nk,core.sign(c,plan,obs,mu,var,[pol[k] for k in nk]))) if nk else {}
            if first is not None:hs[first]=(issue.hold,None)
            for k in ks:
                if pol[k].arm==PS and k!=first:
                    # The same prefix permits immutable reuse of KF and IMM outputs.
                    svc=services[k];svc.tracks[u]=PaidSnapshot(track,obs)
                    hs[k]=(svc.buy(u,obs).hold,None)
            ok=[k for k in ks if pol[k].arm==OLD]
            if ok:hs.update(zip(ok,cg.deadlines(c,plan,obs.covariance,src,[cg.Policy('old','ps',pol[k].alpha,pol[k].scale) for k in ok])))
            for k in ks:
                p=pol[k];h=float(hs[k][0]);states[k][u]=track
                exp[k,u]=t+h;origin[k,u]=t
                r=closed.Purchase(t,plan,h,choice)
                ledgers[k].records.append((u,t,r,h))
                logs[k].append((j,tick,u,group[u],t,track.key.hex(),sig,choice,src,h,zero_reason(p,c,plan,obs,mu,var,src,h)))
    frames=[];rows=[]
    for p,e,log in zip(pol,ledgers,logs):
        tr=pd.DataFrame(log,columns='receipt tick uid group end prefix center_hash choice source hold zero_reason'.split())
        tr['life_s']=np.nan
        rec=[r for r in e.records if r[1]<=170]
        actual=np.stack([truth(world,u,t,np.arange(501)*.02) for u,t,_,_ in rec])
        life=geometry(np.stack([r.center for _,_,r,_ in rec]),actual)['life_s']
        tr.loc[:len(life)-1,'life_s']=life
        bits,sense,switch,data,idle,*_=e._score(0,180,True);rates=closed.loads(e,seed)
        assert abs(sense-budget*closed.COST)<1e-7 and abs(sense+switch+data+idle-180)<1e-7
        np.testing.assert_allclose(rates['capacity_mbps'],bits.sum()/180e6,atol=1e-6)
        frames.append(tr.assign(policy=p.tag))
        for group_name in (['all','R','U'] if scene=='M8' else ['all']):
            v=tr if group_name=='all' else tr[tr.group==group_name]
            valid=v.dropna(subset='life_s')
            rows.append(dict(scene=scene,seed=seed,budget=budget,arm=p.arm,calibration=p.calibration,alpha=p.alpha,scale=p.scale,policy=p.tag,group=group_name,
                receipts=len(v),scored=len(valid),risk_pct=100*(valid.hold>valid.life_s+1e-8).mean(),mean_hold_s=valid.hold.mean(),effective_s=np.minimum(valid.hold,valid.life_s).mean(),
                zero=int((v.hold==0).sum()),rank_collapse=int((v.zero_reason=='rank_collapse').sum()),geometric_20ms=int((v.zero_reason=='geometric_20ms').sum()),
                **{f'src{i}':int((v.source==i).sum()) for i in range(4)},**(rates if group_name=='all' else {})))
    csvwrite(path.with_suffix('.receipts.csv.gz'),pd.concat(frames));csvwrite(path,pd.DataFrame(rows))
    print('sealed',path.name,flush=True)
def run(job):
    scene,seed=job
    if all((F/f'{scene}-{seed}-{b}.csv').exists() for b in (433,849)):return
    world=world_for(scene,seed)
    for b in (433,849):run_world(scene,seed,b,world)
if __name__=='__main__':
    warm()
    with mp.get_context('fork').Pool(int(sys.argv[1])) as pool:
        for _ in pool.imap_unordered(run,[(g,s) for s in SEEDS for g in LOCK['scenes']]):pass
