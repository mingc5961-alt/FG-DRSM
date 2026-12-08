"""Fixed-budget and endogenous EDF with a common paid observation interface and TDMA radio."""
import argparse
import hashlib
import json
import os
from dataclasses import dataclass
from pathlib import Path
import sys
from time import perf_counter

for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[name]='1'
import numpy as np

OUT = Path(__file__).resolve().parent
BASE = OUT.parent
WORK = BASE.parents[1]/'work'
sys.path[:0]=[str(WORK/'local_dec02_engine'),str(BASE.parent/'双窗口双记忆服务器确认'),
              str(BASE/'centers'),str(BASE/'gate'),str(BASE/'tube')]
from engine import COST, DURATION, SLOTS, Engine, Radio, calendar, world_for
from traffic import loads
from feedback import EndpointCalibration

@dataclass
class Purchase:
    end: float
    center: np.ndarray
    hold: float
    choice: str


def signature(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()[:18]


class Service:
    def __init__(self, arm, calibration, hstar):
        from fast_routes import CachedRouteState, NativeRouteState
        from gate_plan_a import GateState
        from m4 import GeoState
        self.arm = arm
        self.route = NativeRouteState() if arm in ('imm','old') else CachedRouteState()
        self.gates = [GateState(hstar) for _ in range(16)]
        self.geo = GeoState(calibration)
        self.fb = EndpointCalibration(arm=='full')
        if arm=='old':
            from old_service import HistoricalCenter
            self.old = HistoricalCenter()

    def buy(self, uid, observation, previous, propensity, delayed):
        self.fb.settle(previous, observation.t, observation.position, propensity, delayed)
        cand = self.route.update(uid, observation.t, observation.position)
        if self.arm=='imm':
            center, choice = cand['native'], 'native'
        elif self.arm=='old':
            center, choice = self.old.update(uid, observation, cand)
        else:
            center,choice = self.gates[uid].update(observation.t, observation.position,
                    cand['native'],cand['external_with_bias'],cand['local'])
        mode = ('physical_blind' if self.arm in ('imm','old','center_blind') else
                'physical' if self.arm=='center' else 'dual')
        token = self.geo.prepare(observation.t,observation.position,uid,cand,center,mode=mode,
                                 observation_covariance=observation.covariance)
        hold = self.geo.issue(token,alpha=self.fb.alpha)
        if not (0 <= hold <= 10 and np.isfinite(center).all()):
            raise ValueError('Invalid paid issuance')
        return Purchase(observation.t,center,float(hold),str(choice))


def replay(scene,seed,clock,arm,calpath,hstar):
    from m4 import Calibration
    from score180 import geometry
    import pandas as pd
    folder = OUT/'runs'
    folder.mkdir(exist_ok=True)
    key = f'{scene}-{seed}-{clock}-{arm}'
    target = folder/(key+'.json')
    if target.exists():
        return
    bench = perf_counter()
    world=world_for(scene,seed)
    selected_cal=(calpath.with_name('native_calibration.json') if arm=='imm' else
                  calpath.with_name('old_calibration.json') if arm=='old' else calpath)
    service=Service(arm,Calibration.load(selected_cal),hstar)
    ledger=Engine.__new__(Engine)
    ledger.world,ledger.radio,ledger.records=world,Radio(world.cfg),[]
    ledger.radio.threshold-=5.
    last=[None]*16
    hidden={}
    trace=[]
    bought=[]
    fixed=clock.startswith('fixed')
    schedule=set(calendar(int(clock[5:]))) if fixed else set()
    due_threshold=.186
    delay=.186
    probe_clock=clock=='variable_probe'
    uniform=np.random.default_rng(np.random.SeedSequence([20261207,seed,133])).random((len(SLOTS),16))
    for tick,now in enumerate(SLOTS):
        if fixed and tick not in schedule:
            continue
        end=now+COST
        if len(bought)<16:
            uid=len(bought)
            p,delayed=1.,False
        else:
            expiry=np.array([r.end+r.hold for r in last])
            origin=np.array([r.end for r in last])
            due=[u for u,when in hidden.items() if when<=end+1e-10]
            if due:
                uid=min(due,key=lambda u:(hidden[u],u))
                del hidden[uid]
                delayed,p=True,.05
            else:
                delayed,p=False,1.
                available=np.array([u for u in range(16) if u not in hidden])
                if not len(available):
                    continue
                uid=int(available[np.lexsort((available,origin[available],expiry[available]))[0]])
                if not fixed and now<expiry[uid]-due_threshold:
                    continue
                # Reserve one actual purchase after expiry. Never fabricate the missed endpoint.
                if probe_clock and end<expiry[uid] and expiry[uid]+delay<=SLOTS[-1]+COST and not hidden:
                    if uniform[tick,uid]<.05:
                        hidden[uid]=expiry[uid]+delay
                        continue
                    p=.95
        obs=world.observe(uid,end)
        r=service.buy(uid,obs,last[uid],p,delayed)
        last[uid]=r
        bought.append(uid)
        ledger.records.append((uid,float(end),r,r.hold))
        trace.append(dict(tick=tick,uid=uid,end=end,paid_position_hash=signature(obs.position),
                          center_hash=signature(r.center),hold=r.hold,choice=r.choice,
                          alpha=service.fb.alpha,p=p,delayed=delayed))
    if fixed:
        assert len(bought)==len(schedule) and {x['tick'] for x in trace}==schedule
    assert bought[:16]==list(range(16)) and not hidden
    bits,sense,switch,data,idle,lost,unavailable,bad=ledger._score(0.,DURATION,True)
    assert abs(sense-len(bought)*COST)<1e-7 and abs(sense+switch+data+idle-DURATION)<1e-7
    rates=loads(ledger,seed)
    np.testing.assert_allclose(rates['capacity_mbps'],bits.sum()/DURATION/1e6,atol=1e-6)
    records=[r for r in ledger.records if r[1]<=DURATION-10.]
    h=np.arange(501)*.02
    truth=np.array([np.stack([np.interp(t+h,world.times,c) for c in world.positions[u].T],axis=1)
                    for u,t,_,_ in records])
    geo=geometry(np.stack([r.center for _,_,r,_ in records]),truth)
    life=geo['life_s']
    holds=np.array([d for *_,d in records])
    probes=16*round(DURATION/.02)
    res=dict(scene=scene,seed=seed,clock=clock,arm=arm,n=len(bought),sensing_s=sense,
             switch_s=switch,data_s=data,idle_s=idle,tx_loss_pct=100*lost/data if data else None,
             outage_pct=100*(unavailable+bad)/probes,service_pct=100*(1-(unavailable+bad)/probes),
             L_s=float(life.mean()),U_s=float(np.maximum(life-holds,0).mean()),O_s=float(np.maximum(holds-life,0).mean()),
             risk_pct=100*float((holds>life+1e-8).mean()),alpha_stats=service.fb.summary(),
             signs=len(records),mean_hold_s=float(holds.mean()),pointing_deg=float(geo['angle_deg_3s'].mean()),
             position_m=float(geo['position_m_3s'].mean()),elapsed_s=perf_counter()-bench,**rates)
    pd.DataFrame(trace).to_csv(folder/(key+'.csv.gz'),index=False)
    tmp=target.with_suffix('.tmp')
    tmp.write_text(json.dumps(res,indent=2,allow_nan=False),encoding='utf8')
    tmp.replace(target)
    print(key, res['n'], round(res['capacity_mbps'],2), round(res['service_pct'],2), round(res['elapsed_s'],1),flush=True)


if __name__=='__main__':
    arg=argparse.ArgumentParser()
    arg.add_argument('--scenes',nargs='+',default=['R16','M8'])
    arg.add_argument('--seeds',type=int,nargs='+',default=[819961,819962])
    arg.add_argument('--clocks',nargs='+',default=['fixed849','fixed433','variable','variable_probe'])
    arg.add_argument('--arms',nargs='+',default=['imm','old','center_blind','center','tube','full'],
                     choices=['imm','old','center_blind','center','tube','full'])
    arg.add_argument('--primary-grid',action='store_true',
                     help='In the randomized variable calendar, compare the frozen and adaptive dual tubes.')
    arg.add_argument('--cal',type=Path,required=True)
    arg.add_argument('--hstar',type=float,required=True)
    args=arg.parse_args()
    sys.path.insert(0,str(WORK/'raw180'))
    for seed in args.seeds:
        for scene in args.scenes:
            for clock in args.clocks:
                for arm in args.arms:
                    if args.primary_grid and clock=='variable_probe' and arm not in ('tube','full'):
                        continue
                    replay(scene,seed,clock,arm,args.cal,args.hstar)
