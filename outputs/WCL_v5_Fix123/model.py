"""Paid-only state shared by calibration, fixed replay and closed-loop issuance."""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
import copy, hashlib, sys
from pathlib import Path
from functools import lru_cache
from types import SimpleNamespace
import numpy as np
OUT=Path(__file__).resolve().parent
V=OUT.parent/'IMM_v4_PlanA_20261207'
sys.path[:0]=[str(V/'loop'),str(V/'tube'),str(V/'gate'),str(V/'centers'),str(OUT.parents[1]/'work/raw180')]
import closed
import old_service as legacy
import lap_phase as phase
import route_centers_a as rc
from fast_routes import forecast,lap_copy
from gate_plan_a import GateState
from score180 import geometry
import m4
import settled
H=rc.H
@lru_cache(None)
def reference():return m4.Calibration.load(V/'tube/calibration.json')
@lru_cache(None)
def old_weights():return legacy.HistoricalCenter().weights
def clone_gate(g):
    c=copy.copy(g)
    for n in ('prior','last_times','paired','single'):setattr(c,n,getattr(g,n).copy())
    return c

def old_external(hist,n,cov,hint):
    t=np.array([f.t for f in hist])
    if len(t)<3 or t[-1]-t[-3]>10:return n
    x=np.stack([v.pos for v in hist])
    packet=legacy.source.query(x,t,40,hint,*legacy.old_bank())
    if packet is None:return n
    lib={}; k=len(packet['flight_ids'])
    for key in ('paths','costs','stretches'):
        v=np.asarray(packet[key]);tmp=np.full((1,8,*v.shape[1:]),np.nan);tmp[0,:k]=v;lib[key]=tmp
    width=legacy.angular_widths(n[None],cov[None])
    features=legacy.external_inputs(n[None],width,lib,np.ones(1,dtype=bool))
    return n+legacy.combine(old_weights(),features)[0][0]

class Track:
    def __init__(self):
        self.hist=[];self.lap=legacy.base.Lap();self.post=None
        self.old_gate=GateState(0,metric='position')
        self.smooth_gate=GateState(2,metric='angle')
        self.key=b'';self.closed_lap=None;self.fast_memory=True
        self.end_cache={};self.delta_cache={};self.departed=set()
    def fork(self):
        new=copy.copy(self);new.hist=self.hist.copy();new.lap=lap_copy(self.lap)
        new.end_cache=self.end_cache.copy();new.delta_cache=self.delta_cache.copy();new.departed=self.departed.copy()
        new.old_gate=clone_gate(self.old_gate);new.smooth_gate=clone_gate(self.smooth_gate)
        return new
    def paid(self,obs,need_old=True,need_smooth=True,need_sources=True):
        t,p=obs.t,obs.position
        x,P,w=rc.update_posterior(self.post,t,p);self.post=(t,x,P,w)
        n,cov=forecast(x,P,w,p)
        legacy.base.append_fix(self.hist,self.lap,obs,n)
        h=self.hist
        tlist=np.array([f.t for f in h]);pos=np.stack([f.pos for f in h])
        v=rc.speed_profile(x,w) if need_sources else np.array([0.])
        if self.fast_memory:
            weights,delta,local_v4=settled.lookup(self,legacy.base,H,pos,tlist,n,need_sources,v[0])
        else:
            ts,ss,delta,ends=legacy.base.memory(h)
            ss=legacy.replay.visit_extension(h,ss,delta,ends)
            weights=legacy.base.both(legacy.base.weights(ts,ends),legacy.base.weights(ss,ends),ends)
            local_v4=rc.local_packet(h,n,v[0]) if need_sources else None
        local=legacy.base.corrected(n,weights,delta)
        j=len(h)-4
        old=smooth=None;name=None
        if need_old:
            if self.closed_lap is None:
                for k in range(1,j-phase.MIN_SEGMENTS+1):
                    accepted=phase.closes(pos,tlist,k,j)
                    if accepted is not None:
                        self.closed_lap=accepted;break
            hint=None if self.closed_lap is None else phase.locate(self.closed_lap,pos[-3:],tlist[-3:])
            ex=old_external(h,n,cov,hint)
            old,name=self.old_gate.update(t,p,n,ex,local)
        self.key=hashlib.sha256(self.key+np.asarray([t,*p,*obs.covariance.ravel()],dtype='<f8').tobytes()).digest()
        if not need_sources:
            return (old,None),name,dict(native=n,cov=cov,donor_count=0,local_count=0)
        bank=rc.external_packet(tlist,pos,n,rc.integral(v),rc.integral(np.maximum(0,v+local_v4['speed_bias'])),v[0])
        if need_smooth:
            smooth,_=self.smooth_gate.update(t,p,n,bank['external_with_bias'],local_v4['local'])
        # Keep the previously validated tube representation. Along-track acceptance here
        # affects residual evidence in the tube only. The historical center above is untouched.
        lp=np.zeros((4,21,3));lw=np.zeros(4)
        if weights:
            axis=h[-1].axes[0];dt=t-h[-2].t;age=min(dt,10)
            prev=h[-2]; projected=legacy.base.interp3([age],H,prev.center)[0]
            bias=((p-prev.pos)/dt-(projected-prev.center[0])/age)@axis
            for k,(j,weight) in enumerate(weights.items()):
                along=delta[j]@axis
                lp[k]=n+delta[j]-np.where(along*bias>0,0.,along)[:,None]*axis
                lw[k]=weight
        c=dict(native=n,cov=cov,local_paths=lp,local_weights=lw,local_count=len(weights),**bank)
        return (old,smooth),name,c

def moments(c,center,R,need_route=True):
    cfg=reference()
    if not need_route:
        tk=m4.build(c,center,'physical',R)
        pm,A,ps=m4.components(tk,cfg.profile,cfg.tau)
        return A[0],(ps+m4.outprod(pm))[0],None
    tk=m4.build(c,center,'dual',R)
    mu,A,S=m4.components(tk,cfg.profile,cfg.tau)
    route=S+m4.outprod(mu)
    # Same centered second-moment convention and separated anchor for every head.
    blind=dict(tk,ne=np.zeros(1),nl=np.zeros(1),cost=np.full(1,np.inf))
    pm,_,ps=m4.components(blind,cfg.profile,cfg.tau)
    phys=ps+m4.outprod(pm)
    delta=m4.direction(c['donor_paths_bias'])-m4.direction(center)[None]
    frac=c['donor_weights']@np.maximum.accumulate(m4.power(delta)<m4.GAIN,axis=-1)
    route*=((1+frac)**2)[None,:,None,None]
    return A[0],phys[0],route[0]

def truth(world,u,t,horizon):
    return np.stack([np.interp(t+horizon,world.times,s) for s in world.positions[u].T],axis=1)

def group(c):return int(c['donor_count']>0)+2*int(c['local_count']>0)

ALPHAS=(.01,.02,.03,.05,.08)
SETTINGS=[(a,1.) for a in ALPHAS]+[(.05,k) for k in (.65,1.5,2.25,3.5)]
CENTERS=('old','smooth')
CAL={849:(819970,819971),433:(819972,819973)}
DEV=(819965,819966)
TEST=tuple(range(819974,819979))
SCENES=('R16','M8')

def finite_rank(y,alpha):
    rank=int(np.ceil((len(y)+1)*(1-alpha)-1e-10))
    return float(y[rank-1]) if 1<=rank<=len(y) else np.inf
def parameters(pool,child,alpha):
    q0=finite_rank(pool,alpha)
    if not np.isfinite(q0):raise ValueError('Insufficient finite pooled physical rank')
    rank_min=int(np.ceil(1/alpha-1-1.e-9)); nmin=max(100,2*rank_min)
    q1=finite_rank(child,alpha); n=len(child)
    if not np.isfinite(q1) or n<rank_min:return q0,0.,0.
    weight=np.clip((n-rank_min+1)/(nmin-rank_min+1),0.,1.)
    return q0,q1,float(weight)
