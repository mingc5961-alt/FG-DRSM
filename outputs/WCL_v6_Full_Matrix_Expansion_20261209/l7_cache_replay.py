"""Reuse a GPU forecast only after verifying the complete causal EDF request sequence."""
import json
import numpy as np
from fixed_replay import p
from latency_replay import sensing_starts,score


def matching_requests(uid,end,hold,delay):
    if not np.isfinite(delay) or delay<0:
        raise ValueError('计算时延须为有限非负秒数')
    starts=sensing_starts(849)
    np.testing.assert_array_equal(end,starts+p.closed.COST)
    expiry=np.zeros(16)
    origin=np.zeros(16)
    cursor=0
    for j,t in enumerate(starts):
        while cursor<j and end[cursor]+delay<=t+1e-12:
            u=uid[cursor]
            origin[u]=end[cursor]
            expiry[u]=end[cursor]+hold[cursor]
            cursor+=1
        chosen=j if j<16 else np.lexsort((np.arange(16),origin,expiry))[0]
        if chosen!=uid[j]:return False
    return True


def replay(cache,scene,seed,delay,transition):
    with np.load(cache,allow_pickle=False) as z:
        uid,end,hold,plans=(z[k] for k in ('uid','time','hold','plan'))
    if plans.shape!=(849,21,3) or hold.shape!=(849,) or uid.shape!=(849,) or not np.isfinite(plans).all() or not np.isfinite(hold).all():
        raise ValueError(f'无效的预测缓存 {cache}')
    if not matching_requests(uid,end,hold,delay):return None
    records=[(u,t,p.closed.Purchase(t,plan,h,'C6'),h) for u,t,plan,h in zip(uid,end,plans,hold)]
    ideal=json.loads(cache.with_suffix('.json').read_bytes())
    if (ideal['scene'],ideal['seed'],ideal['purchases'])!=(scene,seed,849):raise ValueError(cache)
    rates=score(p.world_for(scene,seed),records,seed,delay,transition)
    return dict(ideal,**rates,prediction_cache=cache.name,verified_requests=len(records))
