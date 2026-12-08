from pathb_edf_service import *
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter
from model import truth,geometry,CENTERS

def run(job):
    scene,seed,budget=job
    assert seed in TEST and scene in SCENES and budget in (433,849)
    assert json.loads((D/'online_audit.json').read_bytes())['passed']
    target=D/'worlds'/f'{scene}-{seed}-{budget}.csv'
    if target.exists():return
    archived=PRE.parents[1]/'work/local_dec02_engine/world_cache'/f'physical-v1-{seed}-{scene}.npz'
    assert archived.is_file()
    world=closed.world_for(scene,seed)
    ps=policies(budget)
    K=len(ps)
    empty=[OnlineTrack() for _ in range(16)]
    nodes=[empty.copy() for _ in ps];expiry=np.zeros((K,16));origin=expiry.copy()
    ledgers=[]; logs=[[] for _ in ps]; started=perf_counter()
    for _ in ps:
        eng=closed.Engine.__new__(closed.Engine);eng.world=world;eng.radio=closed.Radio(world.cfg);eng.radio.threshold-=5.;eng.records=[]
        ledgers.append(eng)
    # Probe truth is scored only after all purchases and deadlines have been signed.
    for j,tick in enumerate(closed.calendar(budget)):
        if j%100==0:
            (D/'worlds'/f'{scene}-{seed}-{budget}.progress').write_text(str(j),encoding='ascii')
        t=float(closed.SLOTS[tick]+closed.COST)
        actions=np.full(K,j,int) if j<16 else np.lexsort((np.broadcast_to(np.arange(16),expiry.shape),origin,expiry),axis=1)[:,0]
        buckets=defaultdict(list)
        for k,u in enumerate(actions):buckets[int(u),nodes[k][u]].append(k)
        observations={int(u):world.observe(int(u),t) for u in set(actions)}
        for (u,prev),ids in buckets.items():
            obs=observations[u];track=prev.fork()
            active=[ps[k] for k in ids]
            need_sources=True
            kf_mu,kf_var=track.update_kf(obs.t,obs.position)
            plans,name,c=track.paid(obs,any(p.center=='old' for p in active),
                                    any(p.center=='smooth' for p in active),need_sources)
            src=group(c)
            for center_idx,label in enumerate(CENTERS):
                subset=[k for k in ids if ps[k].center==label]
                if not subset:continue
                plan=plans[center_idx]; chash=closed.signature(plan)
                holds=sign(c,plan,obs,kf_mu,kf_var,[ps[k] for k in subset])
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
    save(target,frame)
    print('done',scene,seed,budget,len(ps),round(perf_counter()-started,1),flush=True)

if __name__=='__main__':
    (D/'worlds').mkdir(exist_ok=True)
    jobs=[(g,s,b) for s in TEST for b in (433,849) for g in SCENES]
    with ProcessPoolExecutor(int(sys.argv[1])) as pool:
        list(pool.map(run,jobs))
