"""Equivalent online IMM forecasts with a process-local bounded cache of paid prefixes."""
from collections import OrderedDict
from hashlib import blake2b
from pathlib import Path
import struct
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'centers'))
from route_centers_a import H,PaidRouteState,imm,memory,update_posterior

_DT=H[1:]
_STAY=(1+np.exp(-2*imm.pre1.MODE_RATE*_DT))/2
_TRANS=np.stack([_STAY,1-_STAY,1-_STAY,_STAY],axis=1).reshape(-1,2,2)
_NOISE=np.eye(3)*(_DT**3*imm.pre1.ACCEL_Q/3)[:,None,None]
_CAPACITY=4096
_CACHE=OrderedDict()


def forecast(x,p,w,pos):
    """Exactly the scalar one-step predictive mixture for all 20 positive horizons."""
    joint=w[None,:,None]*_TRANS
    prior=joint.sum(axis=1)
    weights=joint/prior[:,None,:]
    means=np.einsum('hij,ik->hjk',weights,x)
    difference=x[None,:,None,:]-means[:,None,:,:]
    mixed_cov=(np.einsum('hij,ikl->hjkl',weights,p)
               +np.einsum('hij,hijk,hijl->hjkl',weights,difference,difference))
    dt=_DT
    sv=np.ones((len(dt),2));cv=np.zeros_like(sv)
    ds=np.empty(len(dt));dc=np.empty(len(dt))
    angle=dt*means[:,1,6]
    small=np.abs(angle)<1e-4
    a=angle[small]
    sv[small,1]=1-a*a/6+a**4/120;cv[small,1]=a/2-a**3/24+a**5/720
    ds[small]=-a/3+a**3/30;dc[small]=.5-a*a/8+a**4/144
    a=angle[~small];si,co=np.sin(a),np.cos(a)
    sv[~small,1]=si/a;cv[~small,1]=(1-co)/a
    ds[~small]=(a*co-si)/a**2;dc[~small]=(a*si-(1-co))/a**2
    jac=np.broadcast_to(np.eye(7)[:3],(len(dt),2,3,7)).copy()
    jac[:,:,2,5]=dt[:,None]
    jac[:,:,0,3]=dt[:,None]*sv;jac[:,:,0,4]=-dt[:,None]*cv
    jac[:,:,1,3]=dt[:,None]*cv;jac[:,:,1,4]=dt[:,None]*sv
    vx,vy=means[:,1,3],means[:,1,4]
    jac[:,1,0,6]=dt**2*(ds*vx-dc*vy)
    jac[:,1,1,6]=dt**2*(dc*vx+ds*vy)
    branch=means[:,:,:3]+np.einsum('hbij,hbj->hbi',jac[:,:,:,3:6],means[:,:,3:6])
    branch_cov=jac@mixed_cov@jac.swapaxes(-1,-2)+_NOISE[:,None]
    mu,c=imm._mixture(branch,branch_cov,prior)
    return np.vstack([pos,mu]),np.concatenate([imm.pre1.moment(x,p,w)[1][None,:3,:3],c])


def lap_copy(lap):
    result=memory.Lap()
    result.count=lap.count;result.next=lap.next;result.outside=lap.outside
    # arrive() appends new anchors, but never modifies stored position/heading vectors.
    result.anchors=list(lap.anchors)
    return result


def observed(xyz,t):
    point=np.array(xyz,dtype=float,copy=True)
    if point.shape!=(3,) or not np.isfinite(point).all() or not np.isfinite(t):
        raise ValueError('Expected a finite paid time and one three-dimensional position.')
    point.flags.writeable=False
    return point


class CachedRouteState(PaidRouteState):
    """The digest chains this aircraft's entire paid history through the current observation."""
    def __init__(self):
        super().__init__()
        self.digest={};self.native_posterior={}
        self.hits=0;self.misses=0

    def baseline_native(self,uid,t,xyz):
        point=observed(xyz,t)
        x,p,w=update_posterior(self.native_posterior.get(uid),t,point)
        self.native_posterior[uid]=(t,x,p,w)
        center,cov=forecast(x,p,w,point)
        return dict(native=center,cov=cov,turn=w[1],donor_count=0,local_count=0)

    def update(self,uid,t,xyz):
        point=observed(xyz,t)
        digest=blake2b(self.digest.get(uid,b'')+struct.pack('<qd3d',int(uid),float(t),*point),
                       digest_size=32).digest()
        if digest in _CACHE:
            packet,posterior,fix,lap=_CACHE[digest]
            self.history[uid].append(fix)
            self.laps[uid]=lap_copy(lap)
            self.posterior[uid]=posterior
            _CACHE.move_to_end(digest)
            self.hits+=1
        else:
            x,p,w=update_posterior(self.posterior.get(uid),t,point)
            self.posterior[uid]=(t,x,p,w)
            center,cov=forecast(x,p,w,point)
            packet=self._propose(uid,t,point,center,cov,w[1],x,w)
            for value in packet.values():
                if isinstance(value,np.ndarray):value.flags.writeable=False
            _CACHE[digest]=(packet,self.posterior[uid],self.history[uid][-1],lap_copy(self.laps[uid]))
            if len(_CACHE)>_CAPACITY:_CACHE.popitem(last=False)
            self.misses+=1
        self.digest[uid]=digest
        return dict(packet)


class NativeRouteState(CachedRouteState):
    update=CachedRouteState.baseline_native


if __name__=='__main__':
    from time import perf_counter
    file=Path(__file__).resolve().parents[1]/'centers/paths/dev-R16-0.npz'
    with np.load(file) as z:
        mask=np.isin(z['uid'],[0,4])
        t,xyz,uid=z['t'][mask],z['xyz'][mask],z['uid'][mask]
    def replay(state,coords):
        return [state.update(int(u),ts,p) for u,ts,p in zip(uid,t,coords)]
    def compare(a,b):
        for row,ref in zip(a,b,strict=True):
            for k in row:
                np.testing.assert_allclose(row[k],ref[k],rtol=0,atol=1e-7,equal_nan=True)
    reference=replay(PaidRouteState(),xyz)
    start=perf_counter();replay(PaidRouteState(),xyz);base=perf_counter()-start
    fast=CachedRouteState()
    start=perf_counter();out=replay(fast,xyz);uncached=perf_counter()-start;compare(out,reference)
    start=perf_counter();hits=CachedRouteState();warm=replay(hits,xyz);cached=perf_counter()-start
    compare(warm,reference)
    assert hits.hits==len(t) and all(not r['native'].flags.writeable for r in warm)
    fork=xyz.copy();fork[len(t)//2,1]+=.325
    branch=CachedRouteState();actual=replay(branch,fork)
    compare(actual,replay(PaidRouteState(),fork))
    assert 0<branch.hits<len(t) and branch.misses>0
    start=perf_counter();raw=replay(NativeRouteState(),xyz);direct=perf_counter()-start
    for i,row in enumerate(raw):
        for k in ('native','cov','turn'):np.testing.assert_allclose(row[k],reference[i][k],atol=1e-7,rtol=0)
    print(dict(n=len(t),fork_hits=branch.hits,fork_misses=branch.misses,
               original_ms=1000*base/len(t),cold_ms=1000*uncached/len(t),warm_ms=1000*cached/len(t),
               baseline_ms=1000*direct/len(t)))
