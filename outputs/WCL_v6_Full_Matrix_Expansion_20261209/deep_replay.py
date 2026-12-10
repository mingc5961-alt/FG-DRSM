"""GPU predictions use only paid history. Geometric labels are consumed by the scorer."""
import hashlib
import json
import os
from collections import defaultdict
from types import FunctionType
from pathlib import Path
from functools import lru_cache
import numpy as np
from fixed_replay import p,HERE,OUT,ORIG_LOGS,PROTOCOLS,data_and_bank
from gpu_models import encode,infer,tabpfn_center
from cqr_development import calibration_mask

DEEP=HERE/'E2'
ARMS=('C4','C5','C6','C7','C8','C9')


def histories(users,paid):
    by=defaultdict(lambda:([],[]))
    contexts=[];raw=[];mus=[];vs=[];tracks=defaultdict(p.core.OnlineTrack)
    for u,obs in zip(users,paid):
        t,pos=by[u];t.append(obs.t);pos.append(obs.position)
        raw.append((np.array(t[-16:]),np.array(pos[-16:])))
        contexts.append(encode(*raw[-1]))
        mu,var=tracks[u].update_kf(obs.t,obs.position)
        mus.append(mu);vs.append(var)
    return contexts,raw,np.array(mus),np.array(vs)


def memory_overlay(users,obs,plans):
    current=[None]
    def substitute(x,P,w,pos):
        _,cov=p.m.forecast(x,P,w,pos)
        return current[0],cov
    method=FunctionType(p.m.Track.paid.__code__,dict(vars(p.m),forecast=substitute),argdefs=p.m.Track.paid.__defaults__)
    tracks=defaultdict(p.m.Track)
    out=[]
    for uid,o,native in zip(users,obs,plans):
        current[0]=native
        (center,_),_,_=method(tracks[uid],o,True,False,True)
        out.append(center)
    return np.stack(out)


def physical_matrices(plans,mu,var,R):
    # Match core.matrices' physical second moment using batched per-prefix data.
    uv=p.m.m4.direction(mu)
    drift=uv-p.m.m4.direction(plans)
    base=(np.eye(2)-p.m.m4.outprod(uv))*(np.maximum(var-var[:,:1],0)/np.linalg.norm(mu,axis=-1)**2)[...,None,None]
    jac=p.m.m4.jac(mu)
    anchor=p.m.m4.ANCHOR_C2*(jac@R[:,None]@jac.swapaxes(-1,-2))
    cov=p.m.m4.matrix_fn(base,lambda v:np.maximum(v,1e-12))
    cov[:,0]=0.;drift[:,0]=0.
    return anchor,cov+p.m.m4.outprod(drift)


def predict(arm,model,device,contexts,raw,users,paid,selected):
    if arm=='C9':
        pred=infer(model,'C6',contexts,device)
        return memory_overlay(users,paid,pred)[selected]
    if arm=='C8':
        return np.stack([tabpfn_center(*raw[i],device) for i in selected])
    return infer(model,arm,[contexts[i] for i in selected],device)


def calibration_inputs():
    # Keep exactly the same grouped CQR holdout for every backbone, including
    # neural models that consumed the other 70% of these prefixes for training.
    keys=[];group=[]
    sources={}
    for b,seeds in p.m.CAL.items():
        for seed in seeds:
            for scene in p.m.SCENES:
                path=p.wp.DIR/f'cal-{scene}-{seed}-{b}.npz'
                with np.load(path) as z:
                    names=z['key']
                    keys.extend(names);group.extend((seed,int(u)) for u in z['uid'])
                    sources[scene,seed,b]=names
    unique,idx=np.unique(keys,return_index=True)
    keep=set(unique[calibration_mask(np.asarray(group)[idx])])
    assert len(keep)==432
    return keep,sources


def calibrate_head(arm,model,device):
    from fixed_replay import SIM_BANK
    p.m.legacy.old_bank,p.rc.public_bank=SIM_BANK
    p.rc.external_packet=p.panel.published_packet;p.m.legacy.source.query=p.panel.published_query
    keep,sources=calibration_inputs()
    scores=[];identity=[]
    for (scene,seed,b),names in sources.items():
        take=[]
        for i,k in enumerate(names):
            if k in keep:take.append(i);keep.remove(k)
        if not take:continue
        u,paid,ix,truth,*_=p.panel.sim(scene,seed,b,True)
        ix=ix[take]
        ctx,raw,mu,var=histories(u,paid)
        plans=predict(arm,model,device,ctx,raw,u,paid,ix)
        a,phys=physical_matrices(plans,mu[ix],var[ix],np.stack([paid[i].covariance for i in ix]))
        err=p.m.m4.direction(truth[take,::25])-p.m.m4.direction(plans)
        scores.extend(p.m.m4.knot_scores(err,np.zeros_like(err),a,phys).max(1))
        identity.extend(names[take])
    assert not keep and len(scores)==432
    qs={str(r):float(p.m.finite_rank(np.sort(scores),r)) for r in (.01,.015,.02,.03,.05)}
    if not np.isfinite(list(qs.values())).all():raise ValueError('calibration rank collapsed')
    return dict(levels=qs,calibration_key_sha256=hashlib.sha256(np.sort(identity).tobytes()).hexdigest(),n=432)


def adaptive_units(scene,unit,mode):
    if scene=='AMOVFLY':
        if mode in ('past_days_only','past_days_other_uav'):
            return PROTOCOLS[unit][mode]
    elif scene=='IDF_DS' and mode=='past_days_only':
        day=ORIG_LOGS[unit]['date']
        return [k for k,r in ORIG_LOGS.items() if r['date']<day]
    return []


def score(arm,model,head,scene,unit,mode,device,path):
    u,obs,ix,truth,laps,ref,donors=data_and_bank(scene,unit,mode)
    ctx,raw,mu,var=histories(u,obs)
    plans=predict(arm,model,device,ctx,raw,u,obs,ix)
    a,phys=physical_matrices(plans,mu[ix],var[ix],np.stack([obs[i].covariance for i in ix]))
    hs=[]
    for q in head['levels'].values():
        hs.append(p.m.m4.issue_values(np.zeros_like(plans[:,:,:2]),a,q*q*phys,1.))
    path.parent.mkdir(parents=True,exist_ok=True)
    p.write_npz(path,key=ref.key.to_numpy(str),order=np.array([len(x[0]) for x in raw])[ix],lap=laps,plan=plans,
                grid=list(head['levels']),holds=np.stack(hs),position_m_1s=np.linalg.norm(plans[:,2]-truth[:,50],axis=1),**p.geometry(plans,truth))
