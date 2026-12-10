"""Batch the causal GPU request frontier across independent paired worlds for L7."""
import json
from collections import deque
import numpy as np
from fixed_replay import HERE,p
from foundation_service import DeepService
from latency_replay import score,sensing_starts
from real_link import traces,measure
from stage_e1 import update


def simulate_group(service,scene,seeds,delay,transition,tag):
    paths=[HERE/'wireless'/scene/str(seed)/'849'/f'L7_{tag}.json' for seed in seeds]
    unfinished=[(s,f) for s,f in zip(seeds,paths) if not f.exists()]
    if not unfinished:return
    states=[]
    for seed,path in unfinished:
        states.append(dict(seed=seed,path=path,w=p.world_for(scene,seed),pending=deque(),exp=np.zeros(16),origin=np.zeros(16),records=[]))
    service.reset()
    for j,t in enumerate(sensing_starts(849)):
        batch=[];uids=[]
        for i,state in enumerate(states):
            pending=state['pending']
            while pending and pending[0][0]<=t+1e-12:
                _,u,r=pending.popleft();state['exp'][u]=r.end+r.hold;state['origin'][u]=r.end
            u=j if j<16 else int(np.lexsort((np.arange(16),state['origin'],state['exp']))[0])
            batch.append(state['w'].observe(u,t+p.closed.COST));uids.append(u)
        issued=service.buy_many([(i,u) for i,u in enumerate(uids)],batch)
        for st,u,r in zip(states,uids,issued):
            st['records'].append((u,r.end,r,r.hold))
            st['pending'].append((r.end+delay,u,r))
    for st in states:
        records=st['records'];w=st['w'];seed=st['seed'];path=st['path']
        rates=score(w,records,seed,delay,transition)
        rows=[r for r in records if r[1]<=170]
        L=p.geometry(np.stack([r.center for _,_,r,_ in rows]),np.stack([p.truth(w,u,t,np.arange(501)*.02) for u,t,_,_ in rows]))['life_s']
        h=np.array([v for *_,v in rows])
        path.parent.mkdir(exist_ok=True,parents=True)
        # Retain issued trajectories for subsequent plotting / alternative traffic ledgers.
        p.write_npz(path.with_suffix('.npz'),uid=[r[0] for r in records],time=[r[1] for r in records],
                    hold=[r[3] for r in records],plan=np.stack([r[2].center for r in records]))
        p.jsonwrite(path,dict(scene=scene,seed=seed,method='L7',budget=849,purchases=849,
                   risk_pct=100*(h>L+1e-8).mean(),effective_s=np.minimum(h,L).mean(),**rates))


def run(phase):
    import os
    os.environ['CUDA_VISIBLE_DEVICES']='0'
    svc=None
    ledger={'ideal':(0.,'old')}
    if phase=='delay':
        bench=json.loads((HERE/'E5/service_latency.json').read_bytes())['L7']
        ledger={key:(bench[key]/1000.,'old') for key in ('P50','P95')}
        ledger['charged_P50']=(bench['P50']/1000.,'silent')
    for name,(latency,transition) in ledger.items():
        for scene in p.m.SCENES:
            for start in range(821100,821148,16):
                seeds=list(range(start,start+16))
                if phase=='delay':
                    from l7_cache_replay import replay
                    pending=[]
                    for seed in seeds:
                        folder=HERE/'wireless'/scene/str(seed)/'849'
                        path=folder/f'L7_{name}.json'
                        if path.is_file():
                            existing=json.loads(path.read_bytes())
                            if existing['delay_s']==latency and existing['transition']==transition:continue
                            raise ValueError(f'{path} 与正式 E5 耗时不符')
                        cache=folder/'L7_ideal.npz'
                        result=replay(cache,scene,seed,latency,transition)
                        if result is None:pending.append(seed)
                        else:p.jsonwrite(path,result)
                    seeds=pending
                if seeds:
                    if svc is None:svc=DeepService('C6','cuda:0')
                    simulate_group(svc,scene,seeds,latency,transition,name)
                update(f'L7 {scene} {name} 已完成至母种子 {start+15}')
    if phase!='ideal':return
    from fixed_replay import ORIG_LOGS,ORIG_WINS,PROTOCOLS
    for scene,units in [('AMOVFLY',ORIG_WINS),('IDF_DS',ORIG_LOGS)]:
        for unit in units:
            for cadence in (3.4,6.7):
                path=HERE/'wireless_real'/scene/unit/'L7'/f'{cadence}.json'
                if path.exists():continue
                parts,times,obs=traces(scene,unit,cadence)
                flat=[o for seq in obs for o in seq]
                # Fixed schedule has no outcome-dependent response. Cache one causal
                # prefix per issuance, batching only independent forecasts.
                from gpu_models import encode,infer
                ts=[];xs=[];contexts=[]
                for o in flat:
                    ts.append(o.t);xs.append(o.position);contexts.append(encode(ts,xs))
                svc.reset();plans=infer(svc.model,'C6',contexts,'cuda:0')
                issued=svc.issue([0]*len(flat),flat,plans)
                groups=[];offset=0
                for seq in obs:
                    groups.append(issued[offset:offset+len(seq)]);offset+=len(seq)
                res=measure(unit,parts,times,groups)
                path.parent.mkdir(parents=True,exist_ok=True)
                p.jsonwrite(path,dict(scene=scene,unit=unit,method='L7',cadence_s=cadence,
                              protocols=list(PROTOCOLS[unit].keys() & {'past_days_only','past_days_other_uav','sim_bank','LODO'}) if scene=='AMOVFLY' else ['past_days_only','LODO','sim_bank'],**res))


if __name__=='__main__':
    import sys
    run(sys.argv[1])
