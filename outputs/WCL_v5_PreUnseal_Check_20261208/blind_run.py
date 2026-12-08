"""Independent causal EDF policies share computation only at identical paid histories."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'WCL_v5_Fix123'))
from model import *
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from time import perf_counter
import argparse
import pandas as pd

@dataclass(frozen=True)
class Policy:
    center:str
    arm:str
    alpha:float
    scale:float
    calibration:str='mixed'
    @property
    def tag(self):
        return f'{self.center}-{self.arm}-{self.alpha:g}-{self.scale:g}-{self.calibration}'

ALLOC={'refine115':(1.15,1.15),'refine130':(1.3,1.3),'refine140':(1.4,1.4),
       'alloc01':(.75,1.5),'alloc02':(1.,1.6),'alloc03':(1.5,1.1),'alloc04':(2.,1.15),
       'alloc05':(2.25,1.25),'alloc06':(.75,1.75),'alloc07':(1.8,1.)}
def calibration_key(p):
    return 'mixed' if p.calibration in ALLOC else p.calibration
def policies(budget):
    arms=[('old','ps'),('old','blind'),('old','strat'),('smooth','ps')] if budget==849 else [('old','ps')]
    out=[Policy(c,a,r,k) for c,a in arms for r,k in SETTINGS]
    if budget==433:out.extend(Policy('old','ps',.05,1.,v) for v in ['dense','strict_dense'])
    return out
@lru_cache(None)
def settings():
    data=pd.read_csv(OUT/'calibration.csv')
    table={(r.center,r.arm,round(r.alpha,3),r.source,'mixed'):(r.q0,r.q1,r.weight) for r in data.itertuples()}
    dense=pd.concat(pd.read_csv(f) for f in (OUT/'cal').glob('*-849.csv')).drop_duplicates(['key','center'])
    z=dense[dense.center=='old']; pool=np.sort(z.physical)
    for src in range(4):
        child=np.sort(z.loc[z.source==src,'route'])
        v=parameters(pool,child,.05);table['old','ps',.05,src,'dense']=v
        table['old','ps',.05,src,'strict_dense']=(0.,finite_rank(child,.05),1.)
    return table

def deadlines(c,plan,R,src,labels):
    A,P,S=moments(c,plan,R,any(p.arm=='ps' for p in labels));table=settings()
    keys={(p.center,p.arm,p.alpha,src,calibration_key(p)) for p in labels}
    effective={}; matrices=[];keys_out=[]
    for key in sorted(keys):
        _,arm,_,_,_=key;q0,q1,w=table[key]
        if not np.isfinite(q1) and w:
            effective[key]=0.;continue
        matrix=(1-w)*q0*q0*P
        if w:matrix=matrix+w*q1*q1*(S if arm=='ps' else P)
        matrices.append(matrix);keys_out.append(key)
    if matrices:
        num=len(matrices)
        d=m4.issue_values(np.zeros((num,21,2)),np.broadcast_to(A,(num,*A.shape)),np.stack(matrices),1.)
        effective.update(zip(keys_out,d))
    out=[]
    for p in labels:
        k=(p.center,p.arm,p.alpha,src,calibration_key(p))
        scale=ALLOC.get(p.calibration,(p.scale,p.scale))[int(src>=2)]
        hold=float(min(10,np.floor(effective[k]*scale*50+1.e-8)/50))
        out.append((hold,table[k][2]))
    return out

def run(job):
    scene,seed,budget,*extra=job
    folder='sparse_extra' if extra else 'worlds'
    pass
    target=Path(__file__).resolve().parent/'blind_runs'/f'{scene}-{seed}-{budget}.csv'
    combined=False
    extra_target=OUT/'sparse_extra'/target.name
    if target.exists() and (not combined or extra_target.exists()):return
    if seed in TEST and not (OUT/('sparse_lock.json' if budget==433 else 'locked.json')).exists():raise ValueError('Freeze development before validation')
    assert seed in DEV+TEST and seed not in CAL[433]+CAL[849]
    world=closed.world_for(scene,seed)
    if extra:
        ps=[Policy('old','ps',.05,1.,v) for v in ALLOC]
    else:
        assert seed in TEST and budget==433 and not extra
        ps=[Policy('old','blind',a,1.) for a in (.03,.05,.08)]
        if combined:ps.extend(Policy('old','ps',.05,1.,v) for v in ALLOC)
    K=len(ps)
    empty=[Track() for _ in range(16)]
    nodes=[empty.copy() for _ in ps];expiry=np.zeros((K,16));origin=expiry.copy()
    ledgers=[]; logs=[[] for _ in ps]; started=perf_counter()
    for _ in ps:
        eng=closed.Engine.__new__(closed.Engine);eng.world=world;eng.radio=closed.Radio(world.cfg);eng.radio.threshold-=5.;eng.records=[]
        ledgers.append(eng)
    # Probe truth is scored only after all purchases and deadlines have been signed.
    for j,tick in enumerate(closed.calendar(budget)):
        t=float(closed.SLOTS[tick]+closed.COST)
        actions=np.full(K,j,int) if j<16 else np.lexsort((np.broadcast_to(np.arange(16),expiry.shape),origin,expiry),axis=1)[:,0]
        buckets=defaultdict(list)
        for k,u in enumerate(actions):buckets[int(u),nodes[k][u]].append(k)
        observations={int(u):world.observe(int(u),t) for u in set(actions)}
        for (u,prev),ids in buckets.items():
            obs=observations[u];track=prev.fork()
            active=[ps[k] for k in ids]
            need_sources=True
            plans,name,c=track.paid(obs,any(p.center=='old' for p in active),
                                    any(p.center=='smooth' for p in active),need_sources)
            src=group(c)
            for center_idx,label in enumerate(CENTERS):
                subset=[k for k in ids if ps[k].center==label]
                if not subset:continue
                plan=plans[center_idx]; chash=closed.signature(plan)
                holds=deadlines(c,plan,obs.covariance,src,[ps[k] for k in subset])
                for k,(hold,w) in zip(subset,holds):
                    p=ps[k];nodes[k][u]=track;expiry[k,u]=t+hold;origin[k,u]=t
                    signed=closed.Purchase(t,plan,hold,name if label=='old' else 'smooth')
                    ledgers[k].records.append((u,t,signed,hold))
                    logs[k].append((j,tick,u,t,track.key.hex(),chash,src,w,hold))
    rows=[]; traces=[]
    for p,eng,log in zip(ps,ledgers,logs):
        records=[r for r in eng.records if r[1]<=170]
        actual=np.stack([truth(world,u,t,np.arange(501)*.02) for u,t,_,_ in records])
        geo=geometry(np.stack([r.center for _,_,r,_ in records]),actual)
        ds=np.array([r[3] for r in records]);L=geo['life_s']
        bits,sense,switch,data,idle,lost,unavailable,bad=eng._score(0,closed.DURATION,True)
        rates=closed.loads(eng,seed)
        assert len(eng.records)==budget and abs(sense-budget*closed.COST)<1e-7
        assert abs(sense+switch+data+idle-180)<1e-7
        np.testing.assert_allclose(rates['capacity_mbps'],bits.sum()/180e6,atol=1e-6)
        tr=pd.DataFrame(log,columns=['receipt','tick','uid','end','prefix','center_hash','source','weight','hold'])
        tr['life_s']=np.nan;tr.loc[:len(L)-1,'life_s']=L
        assert tr.uid[:16].tolist()==list(range(16))
        np.testing.assert_array_equal(tr.tick,closed.calendar(budget))
        traces.append(tr.assign(policy=p.tag))
        rows.append(dict(scene=scene,seed=seed,budget=budget,center=p.center,arm=p.arm,alpha=p.alpha,scale=p.scale,
                calibration=p.calibration,policy=p.tag,over=int(np.sum(ds>L+1e-8)),signs=len(records),risk_pct=100*np.mean(ds>L+1e-8),
                effective_s=np.minimum(ds,L).mean(),unused_s=np.maximum(L-ds,0).mean(),late_s=np.maximum(ds-L,0).mean(),
                loss_pct=100*lost/data if data else 0.,service_pct=100*(1-(unavailable+bad)/(16*9000)),sensing_s=sense,
                zero=int(tr.hold.eq(0).sum()),local_only=int(tr.source.eq(2).sum()) if p.arm!='blind' else np.nan,
                shrunk=int(tr.weight.lt(1).sum()),full_fallback=int(tr.weight.eq(0).sum()),**rates))
    tr=pd.concat(traces,ignore_index=True)
    grouped=tr.assign(center=tr.policy.str.split('-').str[0]).groupby(['prefix','center']).center_hash.nunique()
    assert grouped.max()==1
    frame=pd.DataFrame(rows)
    def save(dest,z):
        dest.parent.mkdir(exist_ok=True)
        tr[tr.policy.isin(z.policy)].to_csv(dest.with_suffix('.csv.gz'),index=False)
        tmp=dest.with_suffix('.tmp');z.to_csv(tmp,index=False);tmp.replace(dest)
    if combined:
        extra_rows=frame.calibration.isin(ALLOC)
        save(extra_target,frame[extra_rows]);save(target,frame[~extra_rows])
    else:save(target,frame)
    print('done',target.name,len(ps),'policies',round(perf_counter()-started,1),'s',flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('stage',choices=['dev','test','all']);ap.add_argument('--workers',type=int,default=2)
    ap.add_argument('--extra433',action='store_true');ap.add_argument('--budget',type=int);args=ap.parse_args()
    pass
    seeds=DEV if args.stage=='dev' else TEST if args.stage=='test' else DEV+TEST
    jobs=[(c,s,b) for s in seeds for b in ([args.budget] if args.budget else [433,849]) for c in SCENES]
    if args.stage=='test':jobs.sort(key=lambda j: -j[2])
    if args.extra433: jobs=[(*j,'extra') for j in jobs if j[2]==433]
    with ProcessPoolExecutor(args.workers) as pool:list(pool.map(run,jobs))
