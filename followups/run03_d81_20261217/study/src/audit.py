"""Independent post-issuance audit. Recompute observations, deadlines, lifetime, queue and all summaries."""
from run03_eval import *
from scoring import turns
from ledger import account
WITH_PHYS432=True
def snap(raw,d,life):
    t=np.minimum(d,life);u=np.maximum(life-d,0);o=np.maximum(d-life,0)
    assert np.allclose(t+u,life,rtol=0,atol=1e-12) and np.allclose(t+o,d,rtol=0,atol=1e-12)
    return dict(n=len(life),events=int((d>life+1e-8).sum()),effective=t.sum(),T=t.mean(),U=u.mean(),O=o.mean(),
                R=np.mean(d>life+1e-8),mean_L=life.mean(),mean_d=d.mean(),zero=np.mean(d==0),capped=np.mean(life==10),
                positive_O=o[o>1e-8].tolist(),p95_positive_O=float(np.quantile(o[o>1e-8],.95)) if (o>1e-8).any() else None)
def curve(raw,life):
    ds=issued(raw,np.array(GRID)[:,None])
    return dict(grid=GRID,events=(ds>life+1e-8).sum(axis=1).tolist(),effective=np.minimum(ds,life).sum(axis=1).tolist())
def f432(centers,obs,u):
    import deep_replay as dr
    kfs=defaultdict(v.p.core.OnlineTrack)
    mu,var=map(np.stack,zip(*(kfs[uid].update_kf(o.t,o.position) for uid,o in zip(u,obs,strict=True))))
    a,phys=dr.physical_matrices(centers,mu,var,np.stack([o.covariance for o in obs]))
    q=read(M/'F-Phys432/inner.json')['levels']['0.05']
    raw=v.p.m.m4.issue_values(np.zeros_like(centers[:,:,:2]),a,phys*q**2,1.)
    assert np.isfinite(raw).all()
    return raw
def check_path(w,ev,c,mode,sec,scale,arm,post=False):
    assert c.shape==(849,21,3) and c.dtype==np.float64 and np.isfinite(c).all()
    assert len(ev)==849
    pending=deque();ends=[0.]*16;origins=[0.]*16
    obs=[];records=[];input_hashes=[]
    times=np.asarray(v.sensing_starts(849))
    for j,(x,start) in enumerate(zip(ev,times,strict=True)):
        while pending and pending[0][0]<=start+1e-12:
            _,uid,expiry,origin=pending.popleft()
            ends[uid]=expiry;origins[uid]=origin
        u=j%16 if j<16 or mode=='OPEN' else min(range(16),key=lambda i:(ends[i],origins[i],i))
        t=start+.0031
        assert x['uid']==u and x['t']==t and x['delay']==sec and (('L' in x)==(t<=170))
        assert bool(x['random'])==bool(w.groups[u]==v.engine.GROUPS[5])
        o=w.observe(u,t)
        key=rawsha(np.asarray([u,t,*o.position,*o.covariance.ravel()],dtype='<f8'))
        assert x['input_sha']==key and x['center']==v.p.closed.signature(c[j])
        assert np.isfinite(x['raw']) and heads.duration(x['raw'],scale)==x['d']
        pending.append((t+sec,u,t+x['d'],t))
        obs.append(o);input_hashes.append(key)
        q=v.p.closed.Purchase(t,c[j],x['d'],arm)
        records.append((u,t,q,x['d']))
    assert sum('L' in x for x in ev)==803
    u,t=np.array([x['uid'] for x in ev[:803]]),np.array([x['t'] for x in ev[:803]])
    raw=np.array([x['raw'] for x in ev[:803]])
    d=np.array([x['d'] for x in ev[:803]])
    life=np.array([x['L'] for x in ev[:803]],'<f8')
    truth=truth_at(w,u,t,np.arange(501)*.02)
    replay=np.concatenate([heads.lifetime(c[i:min(803,i+256)],truth[i:i+256]) for i in range(0,803,256)])
    assert np.array_equal(replay,life) and np.array_equal(issued(raw,scale),d)
    z=dict(hold=snap(raw,d,life),prefix_hash=digest(input_hashes),centers=digest([x['center'] for x in ev]),
           life_hash=rawsha(life),full_center_sha=rawsha(c))
    if mode=='OPEN' and post:
        e=errors(c[:803],truth[:,50*HZ])
        z['errors']=e.sum(0).tolist()
        age=np.arange(803)//16+1
        random=np.array([x['random'] for x in ev[:803]],bool)
        groups={'fix1-3':age<=3,'fix4-8':(age>=4)&(age<=8),'fix9-16':(age>=9)&(age<=16),'fix17+':age>=17,
                'repeat':~random,'aperiodic':random}
        bucket=np.searchsorted(read(L/'turn.json')['cuts'],turns(w,u,t),side='right')
        groups.update({f'turn{i}':bucket==i for i in range(3)})
        z['strata']={k:dict(count=int(mask.sum()),sums=e[mask].sum(0).tolist()) for k,mask in groups.items()}
        z['curve']=curve(raw,life)
        if arm=='F' and WITH_PHYS432:
            phys=f432(c,obs,np.arange(849)%16)
            # Raw q-calibrated physical issuance is a diagnostic only. No EDF, no scale optimization.
            z['F432']=dict(raw=phys.tolist(),hold=snap(phys[:803],issued(phys[:803],1.),life),curve=curve(phys[:803],life))
    return z,records
def audit_job(job,post=False):
    f,e,c=location(job)
    item=receipt(job)
    a=item['summary'];mode=job['mode'];arm=job['arm'];seed=job['seed'];panel=job['panel']
    m=WORLDS[v.worldfile(panel,seed).name]
    assert m['arrivals']==a['arrivals']==arrival_sha(seed) and a['physical']==m['physical'] and a['world']==m['world']
    assert a['retrieval_violations']==0 and a['opportunities']==849 and a['censored']==46
    w=world(panel,seed,job['stage'])
    ev,ct=unpacked(e.read_bytes(),c.read_bytes())
    sec=job['seconds']
    r,records=check_path(w,ev,ct,mode,sec,job['scale'],arm,post)
    assert all(r[k]==a[k] for k in ('life_hash','prefix_hash','centers'))
    assert r['hold']['events']==a['events'] and abs(r['hold']['effective']-a['effective'])<1e-8
    if mode=='EDF':
        rec,_=account(w,records,seed,np.full(849,sec),[(32,32)]*849,dict(load_mbps='650',amc='ARCHIVE'))
        assert len(rec['users'])==16
        for k in ('mbps','capacity_mbps','bad_s','active_s','no_plan_s','switch_s','sensing_s','recovery_data_s','empty_s','tail_bits'):
            assert abs(rec[k]-a[k])<=1e-6,(k,job)
        assert abs(sum(rec[x] for x in 'sensing_s switch_s recovery_data_s no_plan_s empty_s active_s'.split())-180)<=1e-6
        assert abs(rec['sensing_s']-2.6319)<1e-6 and abs(sum(u['bits'] for u in rec['users'])/180e6-a['mbps'])<1e-6
        assert abs(min(u['bits'] for u in rec['users'])/180e6-a['min_user'])<=1e-6
        for x,y in zip(rec['users'],a['users'],strict=True):
            for key in x:assert x[key]==y[key],(job,key)
            times=[z['t'] for z in ev if z['uid']==x['uid']]
            assert len(times)==x['fixes']
            x['gaps']=np.diff(times).tolist()
            x['random']=bool(y['random']);x['scored']=y['scored'];x['max_gap']=y['max_gap']
        r['users']=rec.pop('users')
        r['ledger']=rec
    else:assert a['mbps'] is None
    r.update(job=job,receipt_sha=sha(f),trajectory_sha=item['trajectory_sha'],event_sha=item['event_sha'])
    return r
def dest(job):
    return N/'audit'/location(job)[0].relative_to(N/'receipts').with_suffix('.json.zst')
def audit_saved(job):
    target=dest(job);f,e,c=location(job)
    if target.exists():
        z=json.loads(zstandard.ZstdDecompressor().decompress(target.read_bytes()))
        if z['receipt_sha']==sha(f) and z['trajectory_sha']==sha(c) and z['event_sha']==sha(e) and z['job']==job and z['audit_sha']==sha(P/'audit.py'):
            assert z['audit_digest']==digest({k:q for k,q in z.items() if k!='audit_digest'})
            return z['full_center_sha'],z['life_hash'],z['prefix_hash']
    z=audit_job(job,True)
    z['audit_sha']=sha(P/'audit.py')
    z['audit_digest']=digest(z)
    write(target,zstandard.ZstdCompressor(5).compress(v.encode(z)))
    return z['full_center_sha'],z['life_hash'],z['prefix_hash']
def audit_batch(jobs,workers=8):
    prefix={};common={}
    with ProcessPoolExecutor(workers,mp_context=mp.get_context('fork')) as pool:
        for i,(j,x) in enumerate(zip(jobs,pool.map(audit_saved,jobs,chunksize=2),strict=True),1):
            if j['mode']=='OPEN':
                key=j['panel'],j['seed']
                assert prefix.setdefault(key,x[2])==x[2]
                if j['arm'] in ('F','K'):assert common.setdefault(key,x[:2])==x[:2]
            if i%256==0 or i==len(jobs):print(v.now(),'event audit',i,'/',len(jobs))
