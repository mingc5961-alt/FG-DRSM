from binding import *
from latency_replay import active_segments
from traffic import arrivals
from engine import angles,array_gain

def queue(cap,offered):
    cumulative=np.cumsum(cap)
    unused=np.maximum.accumulate(np.maximum(0.,cumulative-offered))
    done=cumulative-unused
    sent=np.diff(np.r_[0.,done]).clip(min=0.)
    assert (sent<=cap+1e-4).all()
    return sent

def account(w,records,seed,delays,pairs,r,save=False,blocked=()):
    end=np.array([v[1] for v in records])
    sim=w.cfg['simulation'];cost=p.closed.COST
    left,right=np.r_[0.,end],np.r_[end-cost,180.]
    quantum=sim['tdma_quantum_s']
    n=np.maximum(0,np.ceil((right-left)/quantum-1e-10).astype(int))
    ep=np.repeat(np.arange(len(n)),n);tick=np.arange(len(ep))
    start=left[ep]+(tick-np.repeat(np.cumsum(n)-n,n))*quantum
    stop=np.minimum(right[ep],start+quantum)
    switch=np.minimum(stop-start,sim['beam_switch_s'])
    start=start+switch
    spent=0.
    for lo,hi in blocked:
        overlap=np.maximum(0,np.minimum(stop,hi)-np.maximum(start,lo))
        spent+=overlap.sum();start+=overlap
    radio=p.closed.Radio(w.cfg);radio.threshold-=5.
    times,packet=arrivals(seed,650)
    users=[];slots=[];full=r['load_mbps']=='FULL'
    for u in range(16):
        ids=np.array([i for i,v in enumerate(records) if v[0]==u and v[2] is not None],int)
        issued=[records[i][2] for i in ids]
        mask=(tick%16==u)&(stop>start)
        offered=packet*len(times[u])
        stats=dict(uid=u,fixes=len(ids),bits=0.,failed_bits=0.,active_s=0.,permitted_s=0.,bad_s=0.,capacity=0.,
                   attempted_bits=0.,offered=0. if full else offered,tail=0. if full else offered,tx_slots=0,permitted_slots=0)
        users.append(stats)
        if not len(ids):continue
        origin=np.array([v.end for v in issued]);hold=np.array([v.hold for v in issued]);centers=np.stack([v.center for v in issued])
        stats['mean_gap_s']=np.diff(origin).mean() if len(origin)>1 else None
        a,b,i,cut=active_segments(start[mask],stop[mask],origin,hold,np.asarray(delays)[ids],'old')
        if not len(a):continue
        mid=(a+b)*.5;h=np.clip((mid-origin[i])*2,0,20);k=h.astype(int)
        pred=centers[i,k]+(h-k)[:,None]*(centers[i,np.minimum(k+1,20)]-centers[i,k])
        f=mid/w.dt;k=f.astype(int);f-=k
        xyz=(1-f)[:,None]*w.positions[u,k]+f[:,None]*w.positions[u,k+1]
        sh=(1-f)*w.shadows[u,k]+f*w.shadows[u,k+1]
        aim=angles(pred);pair=np.array(pairs)[ids[i]]
        rate=np.empty(len(i));bler=rate.copy();loss=rate.copy();margin=rate.copy()
        for arr in set(map(tuple,pair)):
            sel=(pair==arr).all(axis=1)
            nom=radio.snr(pred[sel],aim[sel],arr)
            mcs=np.searchsorted(radio.threshold,nom,side='right').clip(1,len(radio.se))-1
            if r['amc']=='MCS_BACKOFF1':mcs=np.maximum(0,mcs-1)
            actual=radio.snr(xyz[sel],aim[sel],arr,sh[sel])
            rate[sel],bler[sel]=radio.goodput(actual,mcs)
            margin[sel]=actual-radio.threshold[mcs]
            loss[sel]=10*np.log10(np.prod(arr)/array_gain(aim[sel],angles(xyz[sel]),arr))
        dt=b-a;cap=rate*dt
        done=cap if full else queue(cap,packet*np.searchsorted(times[u],cut,side='right'))
        fraction=np.divide(done,cap,out=np.zeros_like(done),where=cap>0).clip(0,1)
        tx=dt*fraction;bad=loss>3
        attempted=done/np.maximum(1-bler,1e-15)
        stats.update(bits=done.sum(),failed_bits=(attempted-done).sum(),attempted_bits=attempted.sum(),active_s=tx.sum(),
          permitted_s=dt.sum(),bad_s=tx[bad].sum(),capacity=cap.sum(),tail=0. if full else offered-done.sum(),
          tx_slots=int((tx>0).sum()),permitted_slots=len(dt),outside_success=done[bad].sum(),inside_failed=(attempted-done)[~bad].sum())
        assert stats['tail']>=-1e-3 and stats['bits']<=stats['attempted_bits']+1e-4
        if save:slots.append(np.column_stack([ids[i],a,b,tx,done,attempted,loss,margin]))
    total=lambda k:sum(x[k] for x in users)
    avail=(stop-start).sum();used=total('permitted_s')
    assert used<=avail+1e-7 and abs(180-len(end)*cost-switch.sum()-avail-spent)<1e-6
    result=dict(mbps=total('bits')/180e6,capacity_mbps=total('capacity')/180e6,sensing_s=len(end)*cost,
                switch_s=switch.sum(),recovery_data_s=spent,no_plan_s=avail-used,empty_s=used-total('active_s'),
                active_s=total('active_s'),bad_s=total('bad_s'),tail_bits=total('tail'),users=users)
    return result,np.vstack(slots) if slots else None
