"""Replay the single-policy deployment entry and independently pick each aircraft by EDF."""
import json

import numpy as np
import pandas as pd

from closed_grid import OUT, closed
from service import V5Service


def verify(scene, seed, budget):
    service = V5Service(budget)
    policy = service.policy.tag
    assert policy == 'old-ps-0.05-1-mixed', (budget, policy)
    folder = 'worlds'
    frame = pd.read_csv(OUT / folder / f'{scene}-{seed}-{budget}.csv.gz')
    signed = frame.loc[frame.policy == policy].reset_index(drop=True)
    ticks = closed.calendar(budget)
    np.testing.assert_array_equal(signed.tick, ticks)
    world = closed.world_for(scene, seed)
    expiry = np.zeros(16)
    origin = np.zeros(16)
    for i, tick in enumerate(ticks):
        uid = i if i < 16 else min(range(16), key=lambda u: (expiry[u], origin[u], u))
        row = signed.iloc[i]
        assert uid == row.uid, (scene, budget, i, 'uid', uid, row.uid)
        end = float(closed.SLOTS[tick] + closed.COST)
        issued = service.buy(uid, world.observe(uid, end))
        assert closed.signature(issued.center) == row.center_hash, (scene, budget, i, 'center')
        assert abs(issued.hold - row.hold) < 1e-10, (scene, budget, i, 'hold', issued.hold, row.hold)
        expiry[uid], origin[uid] = end + issued.hold, end
    return dict(scene=scene, seed=seed, budget=budget, policy=policy, receipts_matched=len(signed))


if __name__ == '__main__':
    checks = [verify('R16', 819974, 433), verify('M8', 819974, 849)]
    (OUT / 'deployment_audit.json').write_text(json.dumps(checks, indent=2), encoding='utf8')
