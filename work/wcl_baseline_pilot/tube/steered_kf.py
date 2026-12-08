"""Common-plan geometric baselines. Both output holds in seconds for the E1 ledger."""
import json
import os
from pathlib import Path
for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'
import numpy as np
from angle_tube import AGES,PATHS,WORK,power_radius,directions

OUT=PATHS.parent/'kinematic_scores'

def extrapolate(t,xyz,uid,q):
    future=np.empty((len(t),len(AGES),3))
    variance=np.empty((len(t),len(AGES)))
    for u in np.unique(uid):
        ix=np.flatnonzero(uid==u)
        x=np.stack([xyz[ix[0]],np.zeros(3)])
        P=np.diag([1.,100.])
        for j,i in enumerate(ix):
            if j:
                dt=t[i]-t[ix[j-1]]
                assert dt>0
                F=np.array([[1.,dt],[0,1.]])
                Q=q*np.array([[dt**3/3,dt**2/2],[dt**2/2,dt]])
                x=F@x
                P=F@P@F.T+Q
                gain=P[:,0]/(P[0,0]+1)
                x+=gain[:,None]*(xyz[i]-x[0])
                P-=np.outer(gain,P[0].copy())
            future[i]=xyz[i]+AGES[:,None]*x[1]
            # Position anchored on today's measurement. Position measurement error
            # has unit variance; conservatively bound its covariance with velocity.
            variance[i]=1+2*AGES*abs(P[0,1])+AGES**2*P[1,1]+q*AGES**3/3
    return future,variance

def estimate(plan,future,variance):
    n=len(plan)
    delta=directions(future)-directions(plan)
    theta=np.arange(32)*np.pi/16
    rays=np.stack([np.cos(theta),np.sin(theta)],axis=-1)
    lut=np.linspace(0,np.pi/2,513)
    rad=power_radius(lut)
    dist=np.linalg.norm(future,axis=-1)
    uv=directions(future)
    cov=(np.eye(2)-uv[...,None]*uv[...,None,:])*(variance/dist**2)[...,None,None]
    eig,vec=np.linalg.eigh(cov)
    contour=np.einsum('...ij,...j,kj->...ki',vec,np.sqrt(np.maximum(eig,0)),rays)
    # Also test the mean in case it is outside the main lobe.
    bound=delta[...,None,:]+np.sqrt(-2*np.log(.1))*contour
    phi=np.mod(np.arctan2(bound[...,1],bound[...,0]),np.pi/2)
    ratio=(np.linalg.norm(bound,axis=-1)/np.interp(phi,lut,rad)).max(axis=-1)
    early=ratio>1
    k=early.argmax(axis=1)
    ids=np.flatnonzero(early.any(axis=1)&(k>0))
    hold=np.where(early[:,0],0.,10.)
    a,b=ratio[ids,k[ids]-1],ratio[ids,k[ids]]
    hold[ids]=np.floor(25*(k[ids]-1+(1-a)/(b-a))+1e-10)/50.
    # Mean-only comparator uses all 501 exact grid samples.
    steps=np.minimum(np.arange(501)//25,19)
    frac=(np.arange(501)/25-steps)[None,:,None]
    move=lambda x:x[:,steps]+frac*(x[:,steps+1]-x[:,steps])
    d=directions(move(future))-directions(move(plan))
    gain=np.prod((np.sinc(16*d)/np.sinc(d/2))**2,axis=-1)
    unsafe=gain<10**(-.3)
    mean=np.where(unsafe.any(axis=1),np.maximum(unsafe.argmax(axis=1)-1,0)/50.,10.)
    return mean,hold

def run(path,q):
    with np.load(path) as z:
        t,xyz,uid,center,prefix=[z[k] for k in ('t','xyz','uid','center','prefix')]
    future,var=extrapolate(t,xyz,uid,q)
    cols=[estimate(center[i:i+64],future[i:i+64],var[i:i+64]) for i in range(0,len(t),64)]
    mu,band=(np.concatenate(v) for v in zip(*cols))
    assert np.isfinite(mu).all() and np.isfinite(band).all()
    tmp=(OUT/path.name).with_suffix('.partial.npz')
    np.savez_compressed(tmp,prefix=prefix,KF_plan_mean=mu,KF_plan_contour=band)
    tmp.replace(OUT/path.name)

if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    fit=WORK.parent/'outputs/WCL基线初验_20261205/center/source_fit.json'
    q=json.loads(fit.read_text(encoding='utf-8'))['kf_q']
    for i,path in enumerate(sorted(PATHS.glob('*-raw.npz'))):
        run(path,q)
        if i%32==0 or i==129: print(i+1,path.name,flush=True)
