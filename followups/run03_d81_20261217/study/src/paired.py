"""Paired basic bootstrap at the mother seed level."""
import numpy as np
from functools import lru_cache
SEED=20261213
B=10000
@lru_cache(None)
def weights(n):
    idx=np.random.default_rng(SEED).integers(0,n,(B,n))
    return np.stack([np.bincount(t,minlength=n) for t in idx]).astype('f8')
def upper(theta,reps):
    if not np.isfinite(theta) or not np.isfinite(reps).all() or np.ptp(reps)<1.e-14:return np.nan
    return float(theta-np.quantile(reps-theta,.05))
def ci(theta,reps):
    if not np.isfinite(theta) or not np.isfinite(reps).all() or np.ptp(reps)<1.e-14:return np.nan,np.nan
    a,b=np.quantile(reps-theta,[.975,.025])
    return float(theta-a),float(theta-b)
def risk(events,total):
    n=len(events);w=weights(n)
    point=float(np.sum(events)/np.sum(total));samples=(w@events)/(w@total)
    return point,upper(point,samples)
def safe(x,y):
    x,y=np.broadcast_arrays(np.asarray(x,float),np.asarray(y,float))
    return np.divide(x,y,out=np.full_like(x,np.nan),where=y!=0)
