"""Position-receipt-only M0/M1/M2 for fixed or policy-generated observation schedules."""
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
import sys

import numpy as np
from scipy.special import softmax
from scipy.spatial import cKDTree

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
WORK=ROOT/'work'
sys.path[:0]=[str(ROOT/'outputs/WCL_v4_仿真验证_20261207/换骨干'),str(WORK/'phase_match'),str(WORK/'twinpilot')]
import imm_paths as imm
import pilot as memory
import retrieve as lookup

H=imm.GRID
K=8
ARC_DT=.2
TOL=1.e-8


def descriptor(x):
    """Short-window descriptor: signed turn, physical curvature, grade, grade change."""
    now,up,previous,old_up,bend=x.T
    chord=np.maximum(.5,(now+previous)*.5*3.5)
    return np.column_stack([bend,6*bend/chord,3*up/np.maximum(now,.5),
                            2*(up/np.maximum(now,.5)-old_up/np.maximum(previous,.5))])


@lru_cache(1)
def public_bank():
    folder=WORK/'raw180/public_bank'
    traces=np.load(folder/'coordinates.npy',mmap_mode='r')
    descriptors=np.load(folder/'descriptors.npy',mmap_mode='r')
    assert traces.shape==(16384,9001,3) and descriptors.shape[:2]==(16384,81)
    tree=cKDTree(descriptor(descriptors.reshape(-1,5).astype(float)))
    arc=np.empty((len(traces),901),np.float32)
    arc[:,0]=0
    for i in range(0,len(traces),64):
        xy=traces[i:i+64,::10,:2].astype(float)
        arc[i:i+len(xy),1:]=np.cumsum(np.linalg.norm(np.diff(xy,axis=1),axis=2),axis=1)
    return traces,tree,arc


def arc_times(arc,ids,distance):
    """Invert per-sortie monotone horizontal arclength for an array of requests."""
    y=np.maximum(distance,0)
    lo=np.zeros(y.shape,int); hi=np.full(y.shape,arc.shape[1]-1,int)
    rows=ids[:,None]
    for _ in range(int(np.ceil(np.log2(arc.shape[1])))):
        mid=(lo+hi)//2
        smaller=arc[rows,mid]<=y
        lo=np.where(smaller,mid,lo);hi=np.where(smaller,hi,mid)
    left=arc[rows,lo]; right=arc[rows,hi]
    frac=np.divide(y-left,right-left,out=np.zeros_like(y),where=right>left)
    return (lo+np.clip(frac,0,1)*(hi-lo))*ARC_DT


def shape(points):
    """Integrated change of horizontal heading and curvature at matching arc vertices."""
    segments=np.diff(points[...,:2],axis=-2)
    lengths=np.linalg.norm(segments,axis=-1)
    angle=np.arctan2(segments[...,1],segments[...,0])
    delta=np.diff(angle,axis=-1)
    delta=np.arctan2(np.sin(delta),np.cos(delta))
    curvature=delta/np.maximum(.5,(lengths[...,:-1]+lengths[...,1:])/2)
    return delta,curvature


def row_sample(traces,ids,t):
    return lookup.sample(traces,ids,np.clip(t,0,180))


def external_packet(times,positions,native,progress,biased_progress,speed):
    empty=np.full((K,len(H),3),np.nan)
    packet=dict(external=native.copy(),external_with_bias=native.copy(),
                donor_paths=empty.copy(),donor_paths_bias=empty.copy(),
                donor_weights=np.zeros(K),donor_ids=np.full(K,-1,dtype=np.int32),
                donor_costs=np.full(K,np.nan),donor_anchors=np.full(K,np.nan),
                donor_count=0,coarse_count=0,ext_valid=False,low_speed=bool(speed<1.5))
    if len(times)<3 or times[-1]-times[-3]>10+TOL:
        return packet
    p=positions[-3:]; dt=np.diff(times[-3:]); v=np.diff(p,axis=0)/dt[:,None]
    xy_speed=np.linalg.norm(v[:,:2],axis=1)
    if min(xy_speed)<.05:
        # Truly stationary short chords have no defined heading: the position history
        # can still rank time-aligned hover donors using its zero turn and grade.
        chord_direction=lookup.external.unit(v[-1:,:2])[0] if xy_speed[-1]>=.05 else np.array([1.,0.])
    else:
        chord_direction=v[-1,:2]/xy_speed[-1]
    axes=np.array([[*chord_direction,0.],[-chord_direction[1],chord_direction[0],0.],[0.,0.,1.]])
    bend=3*(lookup.external.unit(v[-1])-lookup.external.unit(v[0]))@axes[1]
    coarse=descriptor(np.array([[xy_speed[-1],v[-1,2],xy_speed[0],v[0,2],bend]]))[0]
    coarse[1]=6*bend/max(.5,np.mean(xy_speed*dt))
    traces,tree,arc=public_bank()
    _,near=tree.query(coarse,k=64)
    ids,idx=np.divmod(near,len(lookup.external.ANCHORS))
    anchor=lookup.external.ANCHORS[idx]
    packet['coarse_count']=len(ids)
    start=times.searchsorted(times[-1]-40-TOL)
    t=times[start:]-times[-1]
    q=positions[start:]
    # Keep the original polyline vertices; drop zero displacements from angle calculations.
    horiz=np.linalg.norm(np.diff(q[:,:2],axis=0),axis=1)
    keep=np.r_[horiz>.05,True]
    normal=speed>=1.5 and keep.sum()>=3
    if normal:
        q=q[keep]
        length=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(q[:,:2],axis=0),axis=1))]
        distance=length-length[-1]
        origin=arc[ids,np.rint(anchor/ARC_DT).astype(int)].astype(float)
        # Keep a common donor set for the M1 and M1+M2 mapping. The M2
        # correction never changes retrieval or candidate ranking.
        ok=(origin+distance[0]>=0)&(origin+progress[-1]<=arc[ids,-1])
        ids,anchor,origin=ids[ok],anchor[ok],origin[ok]
        if not len(ids):return packet
        reference=row_sample(traces,ids,arc_times(arc,ids,origin[:,None]+distance))
        change,curv=shape(q);candidate_change,candidate_curv=shape(reference)
        angular_gap=candidate_change-change
        angular_gap=np.arctan2(np.sin(angular_gap),np.cos(angular_gap))
        angle_cost=np.mean(np.abs(angular_gap),axis=1)
        curvature_cost=6*np.mean(np.abs(candidate_curv-curv),axis=1)
        qgrade=np.diff(q[:,2])/np.maximum(np.diff(length),.5)
        rgrade=np.diff(reference[:,:,2],axis=1)/np.maximum(np.diff(length),.5)
        cost=angle_cost+curvature_cost+.25*np.mean(np.abs(rgrade-qgrade),axis=1)
    else:
        ok=anchor+t[0]>=0
        ids,anchor=ids[ok],anchor[ok]
        if not len(ids):return packet
        reference=row_sample(traces,ids,anchor[:,None]+t)
        speed_donor=np.linalg.norm(np.diff(reference,axis=1),axis=2)/np.diff(t)
        cost=np.mean(np.abs(speed_donor-np.linalg.norm(np.diff(q,axis=0),axis=1)/np.diff(t)),axis=1)/5
    chosen=lookup.choose(dict(ids=ids,anchors=anchor),cost,K)
    chosen_ids=ids[chosen];chosen_anchor=anchor[chosen]
    n=len(chosen); score=cost[chosen]
    rb=lookup.external.bases(reference[chosen,-1]-reference[chosen,-2])
    # Use identity if a time-fallback donor itself hovers.
    rb[np.linalg.norm(rb[:,0,:],axis=1)<.1]=np.eye(3)
    origin_xyz=row_sample(traces,chosen_ids,chosen_anchor[:,None])
    def aligned(clock):
        out=(row_sample(traces,chosen_ids,clock)-origin_xyz)@rb.swapaxes(1,2)@axes+native[0]
        out[:,0]=native[0]
        return out
    if normal:
        origins=origin[chosen,None]
        target=origins+progress
        clock=arc_times(arc,chosen_ids,target)
        advanced=aligned(clock)
        # No invented continuation beyond the recorded donor. If the corrected
        # path exhausts the trace, use its valid unbiased extension for that donor.
        goal=origins+biased_progress
        enough=goal[:,-1]<=arc[chosen_ids,-1]
        biased=aligned(arc_times(arc,chosen_ids,np.where(enough[:,None],goal,target)))
    else:
        advanced=aligned(chosen_anchor[:,None]+H)
        biased=advanced.copy()
    prob=softmax(-score)
    packet['donor_ids'][:n]=chosen_ids
    packet['donor_anchors'][:n]=chosen_anchor
    packet['donor_paths'][:n]=advanced
    packet['donor_paths_bias'][:n]=biased
    packet['donor_costs'][:n]=score
    packet['donor_weights'][:n]=prob
    packet.update(donor_count=n,ext_valid=True,external=np.einsum('i,ihd->hd',prob,advanced),
                  external_with_bias=np.einsum('i,ihd->hd',prob,biased))
    packet['external'][0]=packet['external_with_bias'][0]=native[0]
    return packet


def local_packet(hist,native,speed):
    q=hist[-1]
    empty=np.full((K,len(H),3),np.nan)
    out=dict(local=native.copy(),lateral=np.zeros_like(native),speed_bias=0.,local_evidence=0,
             local_paths=empty,local_count=0,local_weights=np.zeros(K),temporal_count=0,single_5_7=0)
    if q.motion is None:return out
    points=np.array([x.pos for x in hist])
    start=hist[-min(4,len(hist))].t
    ts=np.array([x.t for x in hist])
    by_time={};by_space={};ends={};ages={};knots={}
    for i,f in enumerate(hist):
        if f.motion is None or f.t+7>=start-TOL:continue
        d=f.motion-q.motion; err=float(d@d)
        dist=np.linalg.norm(f.pos-q.pos)
        cosine=np.clip(f.heading@q.heading,-1,1)
        revisits=(dist<=20 and cosine>=np.cos(np.pi/6) and
                  np.any(np.linalg.norm(points[i+1:-1]-f.pos,axis=1)>30))
        if err>4 and not revisits:continue
        j=np.arange(ts.searchsorted(f.t+2-TOL),ts.searchsorted(f.t+7+TOL,side='right'))
        if not len(j): continue
        age=ts[j]-f.t
        assert np.max(age)<=7+TOL and ts[j[-1]]<start+TOL
        missing=points[j]-f.pos-(memory.interp3(age,H,f.center)-f.center[0])
        knots[i]=missing@f.axes.T; ages[i]=age; ends[i]=set(j)
        if err<=4:by_time[i]=np.exp(-err/2)
        if revisits:by_space[i]=np.exp(-.5*((dist/12)**2+(np.arccos(cosine)/np.deg2rad(20))**2))
    tw=memory.weights(by_time,ends);sw=memory.weights(by_space,ends)
    weights=memory.both(tw,sw,ends)
    if not weights:return out
    def detached(i):
        e=knots[i].copy()
        along=e[:,0].copy()
        e[:,0]=0
        correction=memory.interp3(H,np.r_[0.,ages[i]],np.vstack([np.zeros(3),e]))@q.axes
        # Horizontal projected velocity bias from displacement versus paid age.
        dv=ages[i]@along/(ages[i]@ages[i])
        return correction,dv
    transverse=np.zeros_like(native); bias=0.
    for i,w in weights.items():
        e,dv=detached(i)
        transverse+=.5*w*e; bias+=.5*w*dv
    transverse*=np.minimum(1.,2*H/np.maximum(np.linalg.norm(transverse,axis=1),1e-10))[:,None]
    bias=float(np.clip(bias,-min(3.,.2*speed),min(3.,.2*speed)))
    segment=np.diff(native[:,:2],axis=0)
    direction=segment/np.maximum(np.linalg.norm(segment,axis=1,keepdims=True),1e-10)
    transport=np.zeros_like(native)
    transport[1:,:2]=np.cumsum(bias*np.diff(H)[:,None]*direction,axis=0)
    for j,(i,weight) in enumerate(list(sw.items())[:K]):
        e,_=detached(i)
        out['local_paths'][j]=native+e
        out['local_weights'][j]=weight
    if sw:out['local_weights']/=out['local_weights'].sum()
    out.update(local=native+transport+transverse,lateral=transverse,speed_bias=bias,
               local_evidence=len(weights),local_count=min(K,len(sw)),temporal_count=len(tw),
               single_5_7=sum(len(ages[i])==1 and ages[i][0]>5+TOL for i in weights))
    return out


def speed_profile(x,w):
    # Both CV and CT preserve horizontal speed within each projected mode;
    # the posterior mode mixture still changes with horizon.
    stay=(1+np.exp(-2*imm.pre1.MODE_RATE*H))/2
    trans=np.stack([stay,1-stay,1-stay,stay],axis=1).reshape(-1,2,2)
    joint=w[None,:,None]*trans
    prior=joint.sum(axis=1)
    v=np.einsum('hij,ik->hjk',joint,x[:,3:5])/prior[:,:,None]
    return (prior*np.linalg.norm(v,axis=2)).sum(axis=1)


def integral(v):
    return np.r_[0.,np.cumsum(.5*(v[1:]+v[:-1])*np.diff(H))]


def update_posterior(previous,t,pos):
    if previous is None:
        x,p,w=imm._posteriors(np.array([t]),pos[None,:],np.array([0]))
        return x[0],p[0],w[0]
    prev,x,p,w=previous
    if t<=prev:raise ValueError('Paid times must increase within each aircraft.')
    x,p,w=imm.pre1.predict(x,p,w,t-prev)
    ll=np.empty(2)
    for j in range(2):
        innovation=pos-x[j,:3];s=p[j,:3,:3]+imm.pre1.POSITION_R
        k=np.linalg.solve(s,p[j,:3,:]).T
        x[j]+=k@innovation
        jac=np.eye(7);jac[:,:3]-=k
        p[j]=jac@p[j]@jac.T+k@imm.pre1.POSITION_R@k.T
        ll[j]=-.5*(np.linalg.slogdet(s)[1]+innovation@np.linalg.solve(s,innovation))
    return x,p,softmax(np.log(np.maximum(w,1e-300))+ll)


class PaidRouteState:
    """Independent per-UAV causal state. No truth, future schedule or lap labels are accepted."""
    def __init__(self):
        self.history=defaultdict(list)
        self.laps=defaultdict(memory.Lap)
        self.posterior={}

    def _propose(self,uid,t,pos,native,cov,turn,x,w):
        hist=self.history[uid]
        memory.append_fix(hist,self.laps[uid],SimpleNamespace(t=t,position=pos),native)
        v=speed_profile(x,w)
        loc=local_packet(hist,native,v[0])
        ts=np.array([f.t for f in hist]);xyz=np.stack([f.pos for f in hist])
        ext=external_packet(ts,xyz,native,integral(v),integral(np.maximum(0,v+loc['speed_bias'])),v[0])
        joint=ext['external_with_bias']+loc['lateral'] if ext['ext_valid'] else loc['local'].copy()
        return dict(native=native,cov=cov,turn=turn,speed=v[0],joint=joint,**ext,**loc)

    def update(self,uid,t,xyz):
        xyz=np.asarray(xyz,float)
        if xyz.shape!=(3,) or not np.isfinite(xyz).all() or not np.isfinite(t):
            raise ValueError('Expected a finite paid time and one three-dimensional position.')
        x,p,w=update_posterior(self.posterior.get(uid),t,xyz)
        self.posterior[uid]=(t,x,p,w)
        native=np.empty((len(H),3));cov=np.empty((len(H),3,3))
        native[0]=xyz;cov[0]=imm.pre1.moment(x,p,w)[1][:3,:3]
        for i,h in enumerate(H[1:],start=1):
            fx,fp,fw=imm.pre1.predict(x,p,w,h)
            mu,s=imm.pre1.moment(fx,fp,fw)
            native[i]=mu[:3];cov[i]=s[:3,:3]
        return self._propose(uid,t,xyz,native,cov,w[1],x,w)


def run_paid(t,xyz,uid):
    t,xyz,uid=np.asarray(t,float),np.asarray(xyz,float),np.asarray(uid)
    native,cov,turn=imm.paths(t,xyz,uid)
    native[:,0]=xyz
    x,_,w=imm._posteriors(t,xyz,uid)
    state=PaidRouteState()
    rows=[state._propose(u,ts,pos,n,c,d,means,weights) for u,ts,pos,n,c,d,means,weights
          in zip(uid,t,xyz,native,cov,turn,x,w,strict=True)]
    return {k:np.stack([r[k] for r in rows]) for k in rows[0]}
