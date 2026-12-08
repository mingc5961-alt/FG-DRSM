"""Cache settled donor segments; preserve original matching, ordering, arithmetic and age cut-offs."""
import numpy as np
def lookup(track,base,H,points,times,native,need_v4,speed):
    hist=track.hist;q=hist[-1];empty=(dict(),dict(),dict(local=native,speed_bias=0.))
    start=hist[-min(4,len(hist))].t
    pos=points-q.pos
    near=(pos*pos).sum(1)<=400+1e-8
    track.departed|=set(np.flatnonzero((pos*pos).sum(1)>900))
    if q.motion is None:return empty
    # The dot product used for scores is recomputed exactly as in the historical code.
    valid=[i for i,f in enumerate(hist) if f.motion is not None and f.t+7<start-1e-8]
    if not valid:return empty
    dev=np.stack([hist[i].motion for i in valid])-q.motion
    cand=np.flatnonzero(((dev*dev).sum(1)<=4+1e-9)|near[valid])
    T=[{},{}];R=[{},{}];ends=[{},{}]
    for k in cand:
        i=valid[k];f=hist[i];d=dev[k];err=float(d@d)
        tw=np.exp(-err/2) if err<=4 else 0.
        sw=0.;returned=False
        if near[i]:
            dist=np.linalg.norm(q.pos-f.pos);cosine=np.clip(f.heading@q.heading,-1,1)
            if dist<=20 and cosine>=np.cos(np.pi/6):
                returned=i in track.departed
                if returned or f.lap<q.lap:sw=np.exp(-.5*((dist/12)**2+(np.arccos(cosine)/np.deg2rad(20))**2))
        for kind in (0,1) if need_v4 else (0,):
            if kind==0 and f.t+10>=start:continue
            rs=sw if (kind==0 or returned) else 0.
            if tw==0 and rs==0:continue
            key=(kind,i)
            if key not in track.end_cache:
                lo=i+1 if kind==0 else times.searchsorted(f.t+2-1.e-8)
                hi=times.searchsorted((f.t+10 if kind==0 else f.t+7+1.e-8),side='right')
                track.end_cache[key]=set(range(lo,hi))
            ep=track.end_cache[key]
            if not ep:continue
            ends[kind][i]=ep
            if tw:T[kind][i]=tw if kind else float(tw)
            if rs:R[kind][i]=rs if kind else float(rs)
    def record(i,kind):
        key=(kind,i)
        if key not in track.delta_cache:
            f=hist[i];js=sorted(ends[kind][i]);age=times[js]-f.t
            original=base.interp3(age,H,f.center)-f.center[0]
            past=(points[js]-f.pos-original)@f.axes.T
            dv=0.
            if kind==1:
                along=past[:,0].copy();past[:,0]=0
                dv=age@along/(age@age)
            grid=base.interp3(H,np.r_[0.,age],np.vstack([np.zeros(3),past]))
            track.delta_cache[key]=(grid,dv)
        return track.delta_cache[key]
    ww=[base.both(base.weights(T[k],ends[k]),base.weights(R[k],ends[k]),ends[k]) for k in (0,1)]
    delta={i:record(i,0)[0]@q.axes for i in ww[0]}
    loc=dict(local=native,speed_bias=0.)
    if ww[1]:
        lateral=np.zeros_like(native);bias=0.
        for i,w in ww[1].items():
            grid,dv=record(i,1)
            lateral+=.5*w*(grid@q.axes);bias+=.5*w*dv
        lateral*=np.minimum(1.,2*H/np.maximum(np.linalg.norm(lateral,axis=1),1e-10))[:,None]
        bias=float(np.clip(bias,-min(3.,.2*speed),min(3.,.2*speed)))
        segment=np.diff(native[:,:2],axis=0)
        direction=segment/np.maximum(np.linalg.norm(segment,axis=1,keepdims=True),1e-10)
        transport=np.zeros_like(native);transport[1:,:2]=np.cumsum(bias*np.diff(H)[:,None]*direction,axis=0)
        loc=dict(local=native+transport+lateral,speed_bias=bias)
    return ww[0],delta,loc
