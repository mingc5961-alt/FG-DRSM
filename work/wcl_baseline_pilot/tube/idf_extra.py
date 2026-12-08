"""Apply the unchanged source-trained width and Kalman policies to the IDF logs."""
import json
import sys
from types import SimpleNamespace
import numpy as np
from angle_tube import HERE,WORK,PATHS,ARMS,prior_shape,external_shape,local_shape,boundary_ratio,deadline
from steered_kf import extrapolate,estimate
from kf_natural import directional_limit,holds
sys.path.insert(0,str(WORK/'match_length_180'))
import length_bank

def save(dest,**cols):
    dest.parent.mkdir(exist_ok=True,parents=True)
    temp=dest.with_suffix('.partial.npz')
    np.savez_compressed(temp,**cols)
    temp.replace(dest)

def run(path):
    out=PATHS.parent/'idf_extra'/path.name
    if out.exists():return
    with np.load(path) as z:
        t,x,ids,action,orig,loc,ext,w=[z[k] for k in ('t','xyz','key','action','native','local','external40','width')]
    center=orig.copy()
    center[action=='external']=ext[action=='external']
    center[action=='local']=loc[action=='local']
    uid=np.zeros(len(x),int)
    bp=PATHS.parent/'idf_bank'/path.name
    if not bp.exists():
        paid=[(0,SimpleNamespace(t=ti,position=p)) for ti,p in zip(t,x)]
        save(bp,prefix=ids,**length_bank.retrieve(paid,40))
    with np.load(bp) as bank:
        np.testing.assert_array_equal(ids,bank['prefix'])
        ex,we=external_shape(center,bank)
    lo,wl=local_shape(t,x,uid,center)
    pr=prior_shape(center,w)
    ex+=pr[:,:1]
    radii=json.loads((HERE/'source_fit.json').read_bytes())['scales']
    levels=np.r_[0.,np.geomspace(.0625,16.,99),np.inf]
    scores={}
    for k in ARMS:
        e=we if k in ('Tube_dual','Tube_ext') else np.zeros_like(we)
        l=wl if k in ('Tube_dual','Tube_local') else np.zeros_like(wl)
        shape=(pr+e[...,None,None]*ex+l[...,None,None]*lo)/(1+e+l)[...,None,None]
        ratio=boundary_ratio(shape,radii[k]);scores[k]=deadline(ratio)
        scores[k+'_natural_grid']=np.stack([deadline(ratio*a) for a in levels[:-1]]+[np.zeros(len(t))])
    q=json.loads((WORK.parent/'outputs/WCL基线初验_20261205/center/source_fit.json').read_text(encoding='utf-8'))['kf_q']
    mu,var=extrapolate(t,x,uid,q)
    scores['KF_plan_mean'],scores['KF_plan_contour']=estimate(center,mu,var)
    scores['KF_plan_width_natural_grid']=holds(directional_limit(center,mu,var),levels)
    save(out,prefix=ids,**scores)
    print(path.stem,flush=True)

if __name__=='__main__':
    for p in sorted((HERE.parent/'center'/'idf_cache').glob('*.npz')):
        if not p.name.endswith('.partial.npz'):
            run(p)
