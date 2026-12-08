"""Queue actual radio goodput under shared exogenous packet arrivals."""
from functools import lru_cache

import numpy as np

from engine import COST, DURATION, angles, array_gain


@lru_cache(maxsize=12)
def arrivals(seed, mbps):
    # Nested Poisson streams at three offered loads, identical for matched arms.
    data = []
    max_load, packet = 1400., 1.e5
    for uid in range(16):
        rng = np.random.default_rng(np.random.SeedSequence([20261207,seed,uid]))
        n = rng.poisson(max_load*1e6*DURATION/(16*packet))
        t = np.sort(rng.uniform(0,DURATION,n))
        data.append(t[rng.random(n)<mbps/max_load])
    return data, packet


def loads(engine, seed):
    ends = np.array([record[1] for record in engine.records])
    sim = engine.world.cfg['simulation']
    quantum, switch = sim['tdma_quantum_s'], sim['beam_switch_s']
    left, right = np.r_[0.,ends], np.r_[ends-COST,DURATION]
    n = np.maximum(0,np.ceil((right-left)/quantum-1e-10).astype(int))
    owner = np.arange(n.sum())%16
    block = np.repeat(np.arange(len(n)),n)
    start = left[block]+(np.arange(len(block))-np.repeat(np.r_[0,np.cumsum(n)[:-1]],n))*quantum
    stop = np.minimum(right[block],start+quantum)
    start = np.minimum(stop,start+switch)
    total = 0.
    queued = {load:0. for load in (150,650,1400)}
    offered = {load:0. for load in queued}
    for uid in range(16):
        records = [r for r in engine.records if r[0]==uid]
        origin = np.array([r[1] for r in records])
        expiry = origin+np.array([r[3] for r in records])
        center = np.stack([r[2].center for r in records])
        assigned = owner==uid
        a,b = start[assigned],stop[assigned]
        idx = np.searchsorted(origin,a+1e-10,side='right')-1
        usable = (idx>=0)&(np.minimum(expiry[idx],b)>a)
        ix, a, b = idx[usable],a[usable],np.minimum(expiry[idx],b)[usable]
        midpoint = .5*(a+b)
        h = ((midpoint-origin[ix])*2).clip(0,20)
        k = h.astype(int)
        pred = center[ix,k]+(h-k)[:,None]*(center[ix,np.minimum(20,k+1)]-center[ix,k])
        f = midpoint/engine.world.dt
        k = f.astype(int)
        xyz = engine.world.positions[uid,k]*(1-(f-k)[:,None])+engine.world.positions[uid,k+1]*(f-k)[:,None]
        sh = engine.world.shadows[uid,k]*(1-(f-k))+engine.world.shadows[uid,k+1]*(f-k)
        aim = angles(pred)
        nominal = engine.radio.snr(pred,aim,(32,32))
        mcs = np.searchsorted(engine.radio.threshold,nominal,side='right').clip(1,len(engine.radio.se))-1
        actual = engine.radio.snr(xyz,aim,(32,32),sh)
        capacity = np.cumsum(engine.radio.goodput(actual,mcs)[0]*(b-a))
        total += capacity[-1] if len(capacity) else 0.
        for load in queued:
            times, packet = arrivals(seed,load)
            offered[load] += len(times[uid])*packet
            if len(capacity):
                available = packet*np.searchsorted(times[uid],a,side='right')
                # A slot serves only backlog present at its start. Unused slots cannot be banked.
                idle_service = max(0.,float(np.max(capacity-available)))
                queued[load] += capacity[-1]-idle_service
    scale = 1e6*DURATION
    return dict(capacity_mbps=total/scale, **{f'load_{k}_mbps':v/scale for k,v in queued.items()},
                **{f'offered_{k}_mbps':v/scale for k,v in offered.items()})
