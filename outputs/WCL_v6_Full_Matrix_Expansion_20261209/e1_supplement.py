"""Broadcast clock controls and paid-endpoint ACI for official E1 prefixes."""
from collections import defaultdict
from functools import lru_cache
from types import FunctionType
import numpy as np
from fixed_replay import HERE, OUT, CAL, ORIG_WINS, ORIG_LOGS, p, models, write_arm
from revised_heads import features
from feedback import EndpointCalibration
from cqr_development import calibration_mask


def sensors(scene,unit):
    if scene in ('R16','M8'):
        w=p.world_for(scene,int(unit))
        return [(p.closed.SLOTS[0]+p.closed.COST,170.,w)]
    if scene=='AMOVFLY':
        captured=[]
        class World:
            def __new__(cls):
                w=p.panel.World.__new__(p.panel.World)
                captured.append(w)
                return w
        f=p.panel.fr.load_flight
        loader=FunctionType(f.__code__,dict(f.__globals__,World=World),argdefs=f.__defaults__)
        loader(ORIG_WINS[unit])
        return [(.0031,170.,captured[0])]
    result=[]
    p.panel.logs=ORIG_LOGS
    for t,x,v in p.panel.idf_parts(unit):
        w=p.panel.World.__new__(p.panel.World)
        w.cfg=p.panel.config();w.dt=.02
        w.times=np.arange(int(np.ceil(t[-1]/.02))+2)*.02
        w.noise=p.panel.rng_for('idf-speedybee-frozen-v1',int(ORIG_LOGS[unit]['raw_sha'][:8],16)).normal(size=(1,len(w.times),4))
        w.truth=lambda u,s,t=t,x=x,v=v:(p.panel.fr.linear(t,x,s),p.panel.fr.linear(t,v,s))
        result.append((t[0],t[-1],w))
    return result


def clock_plan(parts,uid,targets,in_phase):
    plans=np.empty((len(targets),21,3))
    epoch=.0031
    phase=np.mod(targets-epoch,1.) if in_phase else np.zeros(len(targets))
    phase=np.round(phase,10)%1
    for offset in np.unique(phase):
        mask=phase==offset
        tmax=targets[mask].max()
        fixes=[]
        for lo,hi,w in parts:
            base=epoch+offset
            n0=max(0,int(np.ceil(lo-base-1e-10)))
            n1=int(np.floor(min(hi,tmax)-base+1e-10))
            fixes.extend(w.observe(uid,float(base+n)) for n in range(n0,n1+1))
        times=np.array([o.t for o in fixes])
        plans[mask]=p.panel.horizon_one(times,fixes,targets[mask])
    return plans


def clock_scores(scene,unit):
    folder=OUT/'clocks'/scene/unit
    folder.mkdir(parents=True,exist_ok=True)
    from fixed_replay import data_and_bank
    users,_,ix,truth,laps,ref,_=data_and_bank(scene,unit,'sim_bank')
    times=ref.time.to_numpy();u=users[ix]
    parts=sensors(scene,unit)
    for phase in (False,True):
        name='in_phase' if phase else 'async'
        plan=np.empty((len(ix),21,3))
        for uid in np.unique(u):
            mask=u==uid
            plan[mask]=clock_plan(parts,int(uid),times[mask],phase)
        write_arm(folder,name,key=ref.key.to_numpy(str),uid=u,time=times,lap=laps,**p.geometry(plan,truth))
    return folder


@lru_cache(maxsize=1)
def residuals():
    arrays=defaultdict(list)
    for path in sorted(CAL.glob('*.npz')):
        with np.load(path) as f:
            for k in ('key','uid','src','seed','x','L'):
                arrays[k].append(f[k])
    d={k:np.concatenate(v) for k,v in arrays.items()}
    _,ix=np.unique(d['key'],return_index=True)
    mask=calibration_mask(np.column_stack((d['seed'][ix],d['uid'][ix])))
    ids=ix[mask]
    s=models()['cqr'].predict(d['x'][ids])-d['L'][ids]
    return np.sort(s),[np.sort(s[d['src'][ids]==g]) for g in range(4)]


def aci(spec):
    from fixed_replay import data_and_bank
    scene,unit,mode=spec
    folder=OUT/'fixed_prefix'/scene/unit/mode
    u,obs,ix,_,_,ref,_=data_and_bank(scene,unit,mode)
    wanted=set(ix)
    # The evaluator issues at the common scoring prefixes. Only later paid
    # fixes update the controller. No dense future or geometric label enters it.
    target=(.01,.015,.02,.03,.05)
    controls=defaultdict(lambda:[EndpointCalibration(target=a) for a in target])
    tracks=defaultdict(p.ReceiptTrack)
    last={}
    pool,child=residuals()
    holds=[];alphas=[]
    for i,(uid,o) in enumerate(zip(u,obs)):
        ctrl=controls[uid]
        records=last.pop(uid,None)
        if records is not None:
            for controller,record in zip(ctrl,records):
                controller.settle(record,o.t,o.position)
        tr=tracks[uid];mu,var=tr.update_kf(o.t,o.position)
        (plan,_),choice,c=tr.paid(o,True,False,True)
        if i not in wanted:continue
        src=p.core.group(c)
        y=models()['cqr'].predict(features(c,plan,o,mu,var)[None])[0]
        hs=[]
        for v in ctrl:
            q0,q1,w=p.m.parameters(pool,child[src],v.alpha)
            hs.append(np.floor(np.clip(y-((1-w)*q0+w*q1),0,10)*50+1e-8)/50)
        holds.append(hs);alphas.append([v.alpha for v in ctrl])
        last[uid]=[p.closed.Purchase(o.t,plan,h,choice) for h in hs]
    folder=OUT/'aci'/scene/unit/mode
    folder.mkdir(parents=True,exist_ok=True)
    write_arm(folder,'T5b',key=ref.key.to_numpy(str),hold=np.array(holds).T,alpha=np.array(alphas).T,target=target)
    return folder
