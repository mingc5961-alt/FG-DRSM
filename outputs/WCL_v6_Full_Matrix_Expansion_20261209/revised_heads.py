"""Paid-only feature construction and revised lifetime heads for replay and EDF."""
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'WCL_v6_Formal_Confirm_20261208'))
import panels as p
from score180 import _dense

TOKEN = ('mu_e','e2','ne','cost','mu_l','l2','nl')


def features(packet, plan, obs, mu, var):
    a, physical, route = p.core.matrices(packet,plan,obs.covariance,mu,var,True)
    token = p.m.m4.build(packet,plan,'dual',obs.covariance)
    drift = p.m.m4.direction(mu)-p.m.m4.direction(plan)
    parts = [a,physical,route,drift,p.core.dynamic(mu,var),*(token[k] for k in TOKEN),
             [packet['donor_count'],packet['local_count']]]
    return np.nan_to_num(np.concatenate([np.ravel(v) for v in parts]),posinf=1e5,neginf=-1e5)


def zhang_delta(history,plan):
    # history is a per-aircraft sequence of (timestamp, measured direction).
    t, ray = history[-1]
    gap = 0.
    v = a = np.zeros(2)
    if len(history)>=2:
        t1, ray1 = history[-2]
        gap = t-t1
        v = (ray-ray1)/gap
        if len(history)>=3:
            t2, ray2 = history[-3]
            a = (v-(ray1-ray2)/(t1-t2))/(0.5*(t-t2))
    h = np.arange(501)[:,None]*.02
    path = p.m.m4.direction(_dense(plan[None])[0])
    return np.max(np.abs(v*h+.5*a*h*(h+gap)-(path-ray)),axis=1)


def zhang_holds(delta,order,cold,scale):
    outside = delta > p.wp.HP * scale
    old = np.where(outside.any(1),np.maximum(0,outside.argmax(1)-1)/50,10.)
    return np.where(order==1,cold,old)


def regression_model():
    from sklearn.ensemble import HistGradientBoostingRegressor
    return HistGradientBoostingRegressor(loss='quantile',quantile=.05,max_iter=90,max_leaf_nodes=15,
                       min_samples_leaf=25,early_stopping=False,random_state=17)
