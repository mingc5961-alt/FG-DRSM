"""Causal purchase-only interface and the published round-robin radio evaluated at actual buys."""
import copy
from collections import Counter
from functools import lru_cache
import json
import os
from pathlib import Path
import sys

import numpy as np

WORK = Path(__file__).resolve().parents[1]
for folder in (WORK/'local_dec02_service', WORK/'twinpilot_geo', WORK/'publish-feedback7/editions/chronos-dual-feedback7-20261201/handoff',
               WORK/'latest-review/editions/g1-icc-server-20261128/source/g1-server-handoff/tools'):
    sys.path.insert(0, str(folder))
from pilot_truth import angles, array_gain
from scenes import config
from routeclock.world import World, GROUPS, rng_for
from routeclock.radio import Radio
from scene_assignment import assign
from aoi_reference import QuotaGrid

GRID = QuotaGrid(quota=849)
SLOTS = np.array([GRID.start_us(i)/1e6 for i in range(GRID.opportunities)])
COST = GRID.fix_us/1e6
DURATION = GRID.service_us/1e6
OUT = WORK.parent/'outputs'/'本机三项验证_20261202'

def calendar(budget):
    all_slots = GRID.fixed_indices()
    step = {849:1,433:2,225:4}[budget]
    indices = all_slots[:16]+all_slots[16::step]
    assert len(indices)==budget
    return indices

def block_index(seed):
    for base in (821100,820024,819900,819800):
        if seed>=base:
            return seed-base
    return seed

@lru_cache(maxsize=2)
def world_for(scene,seed):
    rows = assign(seed,block_index(seed),{'R16':'all_regular','M8':'mixed_balanced'}[scene])
    cfg = config()
    group = [GROUPS[r['motion_type']] for r in rows]
    root = Path(__file__).resolve().parent/'world_cache'
    root.mkdir(exist_ok=True)
    path = root/f'physical-v1-{seed}-{scene}.npz'
    if path.exists():
        w = World.__new__(World)
        w.cfg,w.n,w.dt,w.groups = cfg,16,cfg['simulation']['truth_step_s'],group
        with np.load(path) as data:
            for name in ('positions','velocities','noise','shadows','times'):
                setattr(w,name,data[name])
    else:
        namespace = 'vtc_dec02_paired_v1'
        w = World(cfg,namespace,seed,n=16,groups=group)
        # Separate noise and shadow streams from motion, including for changed UIDs.
        root_seed = cfg['seeds']['data_root']
        w.noise = np.stack([rng_for(namespace+'/noise',seed,i,root_seed).normal(size=(len(w.times),4)) for i in range(16)])
        r = cfg['radio']
        shadow = np.stack([rng_for(namespace+'/shadow',seed,i,root_seed).normal(size=len(w.times)) for i in range(16)])*r['shadow_std_db']
        decay = np.exp(-w.dt/r['shadow_correlation_s'])
        for j in range(1,shadow.shape[1]):
            shadow[:,j] = decay*shadow[:,j-1]+np.sqrt(1-decay**2)*shadow[:,j]
        w.shadows = shadow
        tmp = path.with_suffix(f'.{os.getpid()}.tmp')
        with tmp.open('wb') as f:
            np.savez(f,**{n:getattr(w,n) for n in ('positions','velocities','noise','shadows','times')})
        os.replace(tmp,path)
    return w

def select_rule(v,rule):
    if rule.upper()=='EDF':
        return int(np.lexsort((np.arange(16), -v['age'],v['expiry']))[0])
    if rule.upper()=='MAXAGE':
        return int(np.argmax(v['age']))
    from value_model import select_value
    return select_value(v,rule)

class Engine:
    def __init__(self,scene,seed,backbone='tuned',head='E40',variant='dual'):
        from online_service import OnlineService
        self.scene,self.seed,self.backbone,self.head,self.variant = scene,seed,backbone,head,variant
        self.world = world_for(scene,seed)
        self.service = OnlineService(backbone,variant)
        self.radio = Radio(self.world.cfg)
        self.radio.threshold -= 5.
        self.records = []
        self.last = [None]*16
        self.counts = np.zeros(16,int)

    def clone(self):
        child = copy.copy(self)
        child.records,child.last,child.counts = self.records.copy(),self.last.copy(),self.counts.copy()
        child.service = self.service.fork()
        return child

    def view(self,t):
        origin = np.array([r[1] if r else np.nan for r in self.last])
        expiry = np.array([r[1]+r[3] if r else -np.inf for r in self.last])
        age = np.where(np.isnan(origin),t+10.,t-origin)
        remaining = np.where(np.isfinite(expiry),expiry-t,-10.)
        external = np.stack([r[2].external if r else np.zeros(7) for r in self.last])
        local = np.stack([r[2].local if r else np.zeros(6) for r in self.last])
        radii = np.array([np.linalg.norm(r[2].center[0]) if r else 0. for r in self.last])
        support = np.array([r[2].local_center_support if r else 0 for r in self.last])
        return dict(t=t,origin=origin,expiry=expiry,age=age,remaining=remaining,external=external,
                    local=local,radius=radii,support=support,count=self.counts.copy(),backbone=self.backbone,variant=self.variant,head=self.head)

    def buy(self,uid,start_s):
        if not (0<=uid<16 and 0<=start_s<=DURATION-COST and (not self.records or start_s>=self.records[-1][1]-1e-9)):
            raise ValueError(('Illegal paid acquisition',uid,start_s))
        end = float(start_s+COST)
        result = self.service.buy(uid,self.world.observe(uid,end))
        hold = float(result.holds[self.head])
        assert 0<=hold<=10 and np.isfinite(result.center).all()
        record = (uid,end,result,hold)
        self.records.append(record)
        self.last[uid] = record
        self.counts[uid] += 1
        return result

    def _score(self,lo,hi,probes):
        """Partition only at real purchases. WAIT never resets slots or inserts a switch."""
        if not 0<=lo<=hi<=DURATION:
            raise ValueError((lo,hi))
        ends = np.array([r[1] for r in self.records if r[1]-COST<hi])
        sensing = np.maximum(0,np.minimum(hi,ends)-np.maximum(lo,ends-COST)).sum()
        quantum = self.world.cfg['simulation']['tdma_quantum_s']
        switch = self.world.cfg['simulation']['beam_switch_s']
        left = np.r_[0.,ends]
        right = np.r_[ends-COST,hi]
        n = np.maximum(0,np.ceil((right-left)/quantum-1e-10).astype(int))
        before = np.r_[0,np.cumsum(n)[:-1]]
        indices = np.flatnonzero((right>lo)&(left<hi)&(n>0))
        if len(indices):
            ep = np.repeat(indices,n[indices])
            offsets = np.arange(len(ep))-np.repeat(np.r_[0,np.cumsum(n[indices])[:-1]],n[indices])
            slot = left[ep]+offsets*quantum
            ends_slot = np.minimum(right[ep],slot+quantum)
            data_start = np.minimum(ends_slot,slot+switch)
            switching = np.maximum(0,np.minimum(hi,data_start)-np.maximum(lo,slot)).sum()
            a,b = np.maximum(lo,data_start),np.minimum(hi,ends_slot)
            who = (before[ep]+offsets)%16
        else:
            a=b=who=np.empty(0,int)
            switching=0.
        p = (np.arange(round(DURATION/.02))+.5)*.02 if probes else np.empty(0)
        bits = np.zeros(16)
        data=lost=unavailable=bad=0.
        for uid in range(16):
            records = [r for r in self.records if r[0]==uid and r[1]<=hi]
            if not records:
                unavailable += len(p)
                continue
            origin = np.array([r[1] for r in records])
            expiry = origin+np.array([r[3] for r in records])
            centers = np.stack([r[2].center for r in records])
            use = (who==uid)&(b>a)
            l,r = a[use],b[use]
            ids = np.searchsorted(origin,l+1e-10,side='right')-1
            dt = np.maximum(0,np.minimum(r,expiry[ids])-l)
            valid = (ids>=0)&(dt>0)
            dt = dt[valid]
            mid = l[valid]+dt*.5
            pid = np.searchsorted(origin,p,side='right')-1
            active = (pid>=0)&(p<expiry[pid])
            unavailable += len(p)-active.sum()
            ts = np.r_[mid,p[active]]
            if not len(ts):
                continue
            i = np.r_[ids[valid],pid[active]]
            h = np.clip((ts-origin[i])*2.,0.,20.)
            k = h.astype(int)
            pred = centers[i,k]*(1-(h-k)[:,None])+centers[i,np.minimum(k+1,20)]*(h-k)[:,None]
            h = ts/self.world.dt
            k = h.astype(int)
            xyz = self.world.positions[uid,k]*(1-(h-k)[:,None])+self.world.positions[uid,k+1]*(h-k)[:,None]
            pointing = angles(pred)
            failure = 10*np.log10(1024./array_gain(pointing,angles(xyz),(32,32)))>3.
            m = len(mid)
            bad += failure[m:].sum()
            if m:
                nominal = self.radio.snr(pred[:m],pointing[:m],(32,32))
                mcs = np.searchsorted(self.radio.threshold,nominal,side='right').clip(1,len(self.radio.se))-1
                sh = self.world.shadows[uid,k[:m]]*(1-(h-k)[:m])+self.world.shadows[uid,k[:m]+1]*(h-k)[:m]
                actual = self.radio.snr(xyz[:m],pointing[:m],(32,32),sh)
                bits[uid] = self.radio.goodput(actual,mcs)[0]@dt
                data += dt.sum()
                lost += dt[failure[:m]].sum()
        idle = hi-lo-sensing-switching-data
        assert idle>=-1e-7
        return bits,sensing,switching,data,max(0.,idle),lost,unavailable,bad

    def bits_between(self,start_s,stop_s):
        return float(self._score(start_s,stop_s,False)[0].sum())

    def finish(self):
        bits,sense,switch,data,idle,lost,unav,bad = self._score(0.,DURATION,True)
        denom = 16*round(DURATION/.02)
        gaps = [d for i in range(16) for d in np.diff([r[1] for r in self.records if r[0]==i])]
        recs = self.records
        return dict(fixes=len(recs),net_mbps=float(bits.sum()/DURATION/1e6),risk_pct=float(100*(unav+bad)/denom),
                    unavailable_pct=float(100*unav/denom),bad_probe_pct=float(100*bad/denom),sensing_s=float(sense),
                    switch_s=float(switch),data_s=float(data),idle_s=float(idle),tx_loss_pct=float(100*lost/data) if data else None,
                    per_tx_second_mbps=float(bits.sum()/data/1e6) if data else None,per_unit_mbps=(bits/DURATION/1e6).tolist(),
                    jain=float(bits.sum()**2/(16*(bits@bits))) if bits.any() else None,
                    gap_median_s=float(np.median(gaps)) if gaps else None,
                    gap_p90_s=float(np.percentile(gaps,90)) if gaps else None,gap_p95_s=float(np.percentile(gaps,95)) if gaps else None,
                    gap_gt7_pct=float(100*np.mean(np.array(gaps)>7)) if gaps else None,
                    gap_gt10_pct=float(100*np.mean(np.array(gaps)>10)) if gaps else None,
                    external_available_pct=100*sum(r[2].long_count>0 for r in recs)/max(1,len(recs)),
                    choices=dict(Counter(r[2].choice for r in recs)),
                    single_feedback_receipts=sum(t.single_count for t in self.service.tracks.values()))
