"""Trace-driven single-link replay and traffic accounting on real covered intervals."""
import hashlib
import json
import numpy as np
from fixed_replay import HERE,p,data_and_bank,PROTOCOLS,ORIG_LOGS
from revised_closed_loop import Service
from e1_supplement import sensors
from engine import angles,array_gain

METHODS=('L0','L1','L2_natural','L2_calibrated','L3_shared','L3_native','L4_shared','L4_native',
         'L5_Direct','L5_CQR','L6_native','L8','L9','L10')


def shadow_field(unit,segment,world,n):
    tag=hashlib.sha256(f'WCL-trace-28GHz/{unit}/{segment}'.encode()).digest()
    rng=np.random.default_rng(int.from_bytes(tag[:8],'little'))
    cfg=world.cfg['radio']
    noise=rng.normal(size=n)*cfg['shadow_std_db']
    decay=np.exp(-.02/cfg['shadow_correlation_s'])
    for j in range(1,n):noise[j]=decay*noise[j-1]+np.sqrt(1-decay**2)*noise[j]
    return noise


def measure(unit,parts,scheduled,plans):
    bits=air=lost=duration=bler_dt=0.
    radio=p.closed.Radio(parts[0][2].cfg);radio.threshold-=5.
    backlog=0.
    for j,(lo,hi,world) in enumerate(parts):
        fixes=scheduled[j]
        issued=plans[j]
        end=np.array([v.end for v in issued]);hold=np.array([v.hold for v in issued]);centers=np.stack([v.center for v in issued])
        horizon=end+hold
        # Split 20-ms integration cells at every purchase, expiry and sensing boundary.
        cut=np.unique(np.clip(np.r_[lo,hi,lo+.02*np.arange(int(np.ceil((hi-lo)/.02))),end,end-p.closed.COST,horizon],lo,hi))
        a,b=cut[:-1],cut[1:];dt=b-a;mid=(a+b)/2
        ids=np.searchsorted(end,mid,side='right')-1
        next_id=np.minimum(ids+1,len(end)-1)
        sensing=(mid>=end[next_id]-p.closed.COST)&(mid<end[next_id])
        use=(ids>=0)&(mid<horizon[ids])&~sensing
        capacity=np.zeros(len(mid));ts=mid[use];i=ids[use]
        if len(ts):
            h=np.clip((ts-end[i])*2,0,20)
            k=h.astype(int);aim=angles(centers[i,k]+(h-k)[:,None]*(centers[i,np.minimum(20,k+1)]-centers[i,k]))
            predicted=centers[i,k]+(h-k)[:,None]*(centers[i,np.minimum(20,k+1)]-centers[i,k])
            # World.truth handles one timestamp per call in the frozen simulation.
            if hasattr(world,'positions'):
                xyz=np.column_stack([np.interp(ts,world.times,v) for v in world.positions[0].T])
            else:
                xyz=world.truth(0,ts)[0]
            sh=shadow_field(unit,j,world,int(np.ceil((hi-lo)/.02))+2)
            sh=np.interp((ts-lo)/.02,np.arange(len(sh)),sh)
            nom=radio.snr(predicted,aim,(32,32));mcs=np.searchsorted(radio.threshold,nom,side='right').clip(1,len(radio.se))-1
            rate,bler=radio.goodput(radio.snr(xyz,aim,(32,32),sh),mcs)
            capacity[use]=dt[use]*rate
            air+=dt[use].sum();lost+=dt[use][10*np.log10(1024/array_gain(aim,angles(xyz),(32,32)))>3].sum()
            bler_dt+=dt[use]@bler
        offered=40.625e6*(a-lo)+backlog
        service=np.cumsum(capacity)
        delivered=service[-1]-max(0,float(np.max(service-offered)))
        bits+=delivered;duration+=hi-lo;backlog+=40.625e6*(hi-lo)-delivered
    return dict(duration_s=duration,net_mbps=bits/duration/1e6,spectral_efficiency=bits/duration/400e6,
                transmit_s=air,tx_unlock_pct=100*lost/air if air else None,mean_tx_bler=bler_dt/air if air else None,
                duty_pct=100*air/duration)


def traces(scene,unit,cadence):
    parts=sensors(scene,unit)
    if scene=='AMOVFLY':
        lo,_,w=parts[0];parts=[(0.,180.,w)]
    times=[];obs=[]
    for lo,hi,w in parts:
        first=max(0,int(np.ceil((lo-.0031)/cadence)))
        last=int(np.floor((hi-.0031)/cadence))
        end=.0031+np.arange(first,last+1)*cadence
        times.append(end);obs.append([w.observe(0,float(t)) for t in end])
    return parts,times,obs


def work(item):
    scene,unit,mode,cadence=item
    folder=HERE/'wireless_real'/scene/unit/mode
    path=folder/f'{cadence}.csv'
    if path.is_file():return str(path)
    data_and_bank(scene,unit,mode)
    parts,times,obs=traces(scene,unit,cadence)
    rows=[]
    for name in METHODS:
        service=Service(name)
        plans=[[service.buy(0,o) for o in seq] for seq in obs]
        result=measure(unit,parts,times,plans)
        day=PROTOCOLS[unit]['day'] if scene=='AMOVFLY' else ORIG_LOGS[unit]['date']
        rows.append(dict(scene=scene,unit=unit,day=day,protocol=mode,cadence_s=cadence,method=name,**result))
    folder.mkdir(parents=True,exist_ok=True)
    p.csvwrite(path,p.pd.DataFrame(rows))
    return str(path)
