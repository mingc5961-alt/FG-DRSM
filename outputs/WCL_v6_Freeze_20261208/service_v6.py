"""Frozen v6 default service; one instance per world, paid observations only."""
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCK = HERE / 'formal_lock_v6.json'
sys.path.insert(0, str(HERE.parent / 'WCL_v5_PathB_Stage2_Loop_20261208'))
import pathb_edf_service as core

class V6Service:
    def __init__(self, budget=849):
        settings = json.loads(LOCK.read_bytes())
        if budget not in settings['budgets']:
            raise ValueError('Expected a budget of 433 or 849 purchases')
        self.policy = core.cg.Policy(**settings['deployment'])
        if self.policy.arm != core.PS or core.Q != settings['tube_settings']['kf_q']:
            raise ValueError('Frozen KF configuration disagrees with the service')
        self.tracks = defaultdict(core.OnlineTrack)

    def buy(self, uid, observation):
        track = self.tracks[uid]
        mean, variance = track.update_kf(observation.t, observation.position)
        (center, _), choice, sources = track.paid(
            observation, need_old=True, need_smooth=False, need_sources=True
        )
        (hold, _), = core.sign(sources, center, observation, mean, variance, [self.policy])
        return core.closed.Purchase(observation.t, center, hold, choice)

