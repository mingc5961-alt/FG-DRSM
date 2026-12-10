"""Frozen TDMA cells with a second counter for the time used by queued payload."""
import numpy as np
from common_patch import p
import latency_replay as frozen
from engine import angles,array_gain
from traffic import arrivals

def queue_ledger(capacity,offered,duration,misaligned):
    service=np.cumsum(capacity)
    unused=np.maximum.accumulate(np.maximum(service-offered,0.))
    delivered=service-unused
    # At a permitted cell with zero link service, a nonempty queue still transmits.
    backlog=np.maximum(0.,offered-np.r_[0.,delivered[:-1]])
    fraction=np.divide(np.minimum(backlog,capacity),capacity,out=(backlog>0).astype(float),where=capacity>0)
    active=duration*fraction
    reference=service[-1]-max(0.,np.max(service-offered))
    error=abs(float(delivered[-1]-reference))
    if error>1e-9:raise ArithmeticError(f'queue error {error} bits')
    return delivered[-1],reference,active.sum(),active[misaligned].sum()

def dual(world,records,seed,delay,transition):
    end=np.array([r[1] for r in records])
    sim=world.cfg['simulation']
    left,right=np.r_[0.,end],np.r_[end-p.closed.COST,180.]
    quantum=sim['tdma_quantum_s']
    n=np.maximum(0,np.ceil((right-left)/quantum-1e-10).astype(int))
    ep=np.repeat(np.arange(len(n)),n)
    tick=np.arange(len(ep))
    start=left[ep]+(tick-np.repeat(np.cumsum(n)-n,n))*quantum
    stop=np.minimum(right[ep],start+quantum)
    start=np.minimum(stop,start+sim['beam_switch_s'])
    radio=p.closed.Radio(world.cfg);radio.threshold-=5.
    times,packet=arrivals(seed,650)
    served=reference=air=lost=active=active_lost=0.
    for u in range(16):
        issued=[r[2] for r in records if r[0]==u]
        origin=np.array([r.end for r in issued]);hold=np.array([r.hold for r in issued]);centers=np.stack([r.center for r in issued])
        mask=(tick%16==u)&(stop>start)
        a,b,idx,cut=frozen.active_segments(start[mask],stop[mask],origin,hold,delay,transition)
        if not len(a):continue
        mid=(a+b)*.5;h=np.clip((mid-origin[idx])*2,0,20);k=h.astype(int)
        plan=centers[idx,k]+(h-k)[:,None]*(centers[idx,np.minimum(k+1,20)]-centers[idx,k])
        frac=mid/world.dt;k=frac.astype(int);frac-=k
        xyz=(1-frac)[:,None]*world.positions[u,k]+frac[:,None]*world.positions[u,k+1]
        shadow=(1-frac)*world.shadows[u,k]+frac*world.shadows[u,k+1]
        aim=angles(plan);nominal=radio.snr(plan,aim,(32,32))
        mcs=np.searchsorted(radio.threshold,nominal,side='right').clip(1,len(radio.se))-1
        rate=radio.goodput(radio.snr(xyz,aim,(32,32),shadow),mcs)[0]
        bad=10*np.log10(1024/array_gain(aim,angles(xyz),(32,32)))>3
        dt=b-a
        bits,ref,on,off=queue_ledger(rate*dt,packet*np.searchsorted(times[u],cut,side='right'),dt,bad)
        served+=bits;reference+=ref;air+=dt.sum();lost+=dt[bad].sum();active+=on;active_lost+=off
    old=frozen.score(world,records,seed,delay,transition)
    err=max(abs(served-reference),abs(served/180e6-old['load_650_mbps'])*180e6)
    permitted=100*lost/air if air else None
    if err>1e-9 or permitted!=old['tx_unlock_pct']:raise AssertionError((err,permitted,old))
    return dict(**old,delivered_bits=served,queue_error_bits=err,permitted_window_unlock_pct=permitted,active_tx_unlock_pct=100*active_lost/active if active else None,active_tx_s=active)
