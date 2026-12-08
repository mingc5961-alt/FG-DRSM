"""V5 operational service. One instance per world; observations must be paid and chronological."""
import json
from collections import defaultdict
from closed_grid import Policy, Track, OUT, group, deadlines, closed
class V5Service:
    def __init__(self,budget=849):
        lock=json.loads((OUT/'formal_lock.json').read_text(encoding='utf8'))
        if budget not in lock['budgets']:raise ValueError('Expected an 849- or 433-purchase budget')
        self.policy=Policy(**lock['deployment'])
        self.tracks=defaultdict(Track)
    def buy(self,uid,observation):
        track=self.tracks[uid]
        (plan,_),choice,c=track.paid(observation,need_old=True,need_smooth=False,need_sources=True)
        (hold,_),=deadlines(c,plan,observation.covariance,group(c),[self.policy])
        return closed.Purchase(observation.t,plan,hold,choice)
