"""Feedback EDF and frozen TDMA/traffic accounting with delayed plan activation."""
from collections import deque
import numpy as np
from revised_heads import p
from engine import angles, array_gain
from traffic import arrivals


def sensing_starts(budget):
    if budget in (433,849):
        return p.closed.SLOTS[np.asarray(p.closed.calendar(budget),int)]
    from aoi_reference import QuotaGrid
    grid=QuotaGrid(quota=budget,budget_us=max(3_000_000,budget*3100))
    return np.array([grid.start_us(i)/1e6 for i in grid.fixed_indices()])


def run_edf(world,seed,budget,buy,delay_s,transition='old',round_robin=False):
    if delay_s<0 or transition not in ('old','silent'):raise ValueError((delay_s,transition))
    pending=deque()
    active_expiry=np.zeros(16)
    origin=np.zeros(16)
    records=[]
    for j,start in enumerate(sensing_starts(budget)):
        # Decide whom to sense before the 3.1 ms sensing interval.
        while pending and pending[0][0]<=start+1e-12:
            _,u,issued=pending.popleft()
            active_expiry[u]=issued.end+issued.hold
            origin[u]=issued.end
        u=j%16 if round_robin or j<16 else int(np.lexsort((np.arange(16),origin,active_expiry))[0])
        end=start+p.closed.COST
        issued=buy(u,world.observe(u,end))
        pending.append((end+delay_s,u,issued))
        records.append((u,end,issued,issued.hold))
    return records,score(world,records,seed,delay_s,transition)


def active_segments(start,stop,origin,hold,delay,transition):
    """Split a user's assigned data slots at that user's activation events."""
    activation=origin+delay
    # All boundaries are causal events. A newly activated plan keeps the original anchor time.
    boundaries=activation if transition=='old' else np.sort(np.r_[origin,activation])
    left=np.searchsorted(boundaries,start,side='right')
    right=np.searchsorted(boundaries,stop,side='left')
    counts=np.maximum(0,right-left)+1
    slot=np.repeat(np.arange(len(start)),counts)
    offset=np.arange(len(slot))-np.repeat(np.cumsum(counts)-counts,counts)
    a=start[slot].copy(); b=stop[slot].copy()
    internal=offset>0
    a[internal]=boundaries[left[slot[internal]]+offset[internal]-1]
    internal=offset<counts[slot]-1
    b[internal]=boundaries[left[slot[internal]]+offset[internal]]
    idx=np.searchsorted(activation,a+1e-12,side='right')-1
    valid=idx>=0
    if transition=='silent':
        valid &= idx==np.searchsorted(origin,a+1e-12,side='right')-1
    b=np.minimum(b,(origin+hold)[idx])
    use=valid&(b>a)
    return a[use],b[use],idx[use],start[slot[use]]


def score(world,records,seed,delay,transition):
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
    total=served=air=bad=0.
    times,packet=arrivals(seed,650)
    for u in range(16):
        issued=[r[2] for r in records if r[0]==u]
        origin=np.array([r.end for r in issued]);hold=np.array([r.hold for r in issued]);center=np.stack([r.center for r in issued])
        mask=(tick%16==u)&(stop>start)
        a,b,idx,arrival_cut=active_segments(start[mask],stop[mask],origin,hold,delay,transition)
        if not len(a):continue
        mid=(a+b)*.5;h=np.clip((mid-origin[idx])*2,0,20);k=h.astype(int)
        plan=center[idx,k]+(h-k)[:,None]*(center[idx,np.minimum(k+1,20)]-center[idx,k])
        frac=mid/world.dt;k=frac.astype(int);frac-=k
        xyz=(1-frac)[:,None]*world.positions[u,k]+frac[:,None]*world.positions[u,k+1]
        shadow=(1-frac)*world.shadows[u,k]+frac*world.shadows[u,k+1]
        pointing=angles(plan);nominal=radio.snr(plan,pointing,(32,32))
        mcs=np.searchsorted(radio.threshold,nominal,side='right').clip(1,len(radio.se))-1
        actual=radio.snr(xyz,pointing,(32,32),shadow)
        capacity=np.cumsum(radio.goodput(actual,mcs)[0]*(b-a))
        available=packet*np.searchsorted(times[u],arrival_cut,side='right')
        total+=capacity[-1];served+=capacity[-1]-max(0.,np.max(capacity-available))
        air+=(b-a).sum()
        bad+=(b-a)[10*np.log10(1024/array_gain(pointing,angles(xyz),(32,32)))>3].sum()
    return dict(delay_s=delay,transition=transition,load_650_mbps=served/180e6,
                capacity_mbps=total/180e6,transmit_s=air,tx_unlock_pct=100*bad/air if air else None)
