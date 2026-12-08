"""Sweep the size of the uncertainty ellipse around the predicted moving position.

Use an inscribed convex 32-gon of the exact UPA half-power main lobe. An offset
ellipse fits inside each facet if center projection + scaled directional standard
deviation <= the facet intercept. This gives the admissible size per time knot.
"""
import numpy as np
from angle_tube import PATHS,WORK,power_radius,directions
from steered_kf import extrapolate
import json

def directional_limit(plan,mu,var):
    az=np.arange(32)*2*np.pi/32
    xy=np.stack([np.cos(az),np.sin(az)],axis=-1)
    vertices=power_radius(az)[:,None]*xy
    edge=np.roll(vertices,-1,axis=0)-vertices
    fac=np.stack([edge[:,1],-edge[:,0]],axis=-1)
    fac/=np.linalg.norm(fac,axis=1,keepdims=True)
    b=(vertices*fac).sum(-1)
    uv=directions(mu)
    drift=(uv-directions(plan))@fac.T
    variance=(1-(uv@fac.T)**2).clip(0,1)*var[...,None]/(np.linalg.norm(mu,axis=-1)[...,None]**2)
    return ((b-drift)/np.maximum(np.sqrt(-2*np.log(.1)*variance),1e-12)).min(axis=-1)

def holds(limit,levels):
    out=[]
    for scale in levels:
        bad=limit<scale
        k=bad.argmax(axis=1)
        ids=np.flatnonzero(bad.any(axis=1)&(k>0))
        hold=np.where(bad[:,0],0.,10.)
        if len(ids):
            a,b=limit[ids,k[ids]-1],limit[ids,k[ids]]
            hold[ids]=np.floor(25*(k[ids]-1+(a-scale)/(a-b))+1e-10)/50.
        out.append(hold)
    result=np.stack(out)
    assert np.isfinite(result).all() and np.all(np.diff(result,axis=0)<=1e-8)
    return result

if __name__=='__main__':
    folder=PATHS.parent/'kf_natural_grid'
    folder.mkdir(exist_ok=True)
    fit=WORK.parent/'outputs/WCL基线初验_20261205/center/source_fit.json'
    q=json.loads(fit.read_text(encoding='utf-8'))['kf_q']
    for path in PATHS.glob('*-raw.npz'):
        with np.load(path) as z:
            mu,var=extrapolate(z['t'],z['xyz'],z['uid'],q)
            lim=directional_limit(z['center'],mu,var)
            grid=holds(lim,np.r_[0.,np.geomspace(.0625,16.,99),np.inf])
            np.savez_compressed(folder/path.name,prefix=z['prefix'],KF_plan_width_natural_grid=grid)
    print('Completed',len(list(folder.glob('*-raw.npz'))))
