from study_config import *
import gpu_models as gm,deep_training as dt,deep_replay as dr,cqr_development as cqr
def d1():
    t=time.monotonic()
    keys,groups,_,_=cqr.calibration_data()
    m=cqr.calibration_mask(groups)
    assert set(map(tuple,groups[m])).isdisjoint(set(map(tuple,groups[~m])))
    assert len(keys)==1440 and sum(m)==432 and set(keys[m])==dr.calibration_inputs()[0]
    info=read(E/'C7/audit/development_inputs.json')
    for k,x in [('prefix_sha256',keys),('calibration_keys',keys[m]),('train_keys',keys[~m]),('groups_sha256',groups),('mask',m)]:
        assert rawsha(x)==info[k],k
    table(N/'prefixes.csv',[dict(key=str(k),seed=g[0],uid=g[1],part='calibration' if a else 'development') for k,g,a in zip(keys,groups,m,strict=True)])
    assert sha(BANK)==dw.BANK_SHA
    bank=np.load(BANK,mmap_mode='r')
    assert bank.shape==(16384,9001,3)
    sim,dev=dt.simulation_samples(),dt.development_samples()
    assert len(sim[0])==16384 and len(dev[0])==1008
    meta=dict(bank=dw.BANK_SHA,calibration_key=QKEY,source=signed([P/'prepare_data.py',Path(dt.__file__),Path(gm.__file__),Path(dw.__file__)]))
    for group,arrs in [('simulation',sim),('development',dev)]:
        hashes=[rawsha(x) for x in arrs]
        assert hashes==read(archive('C4')/'training.json')[group],group
        if group=='simulation':assert hashes==read(archive('C7')/'training_inputs.json')['simulation']
        for k,x in zip(dw.SHAPES,arrs,strict=True):
            assert np.isfinite(x).all()
            np.save(C/(group+'_'+k+'.npy'),x)
        meta[group]=hashes
        print(group,hashes)
    for u in (0,138,16383):
        ids=dw.order(u)
        assert sorted(ids)==list(range(81))
        for j in ids:
            tr,ix=dw.sample(bank[u],u,j,gm.encode)
            assert ix[-1]==500+100*j and ix[0]>=0 and np.isfinite(tr[2]).all()
            changed=bank[u].copy();changed[ix[-1]+1:]+=7
            alt,_=dw.sample(changed,u,j,gm.encode)
            assert all(rawsha(tr[k])==rawsha(alt[k]) for k in (0,1)) and rawsha(tr[2])!=rawsha(alt[2])
    meta['files']=signed(C.glob('*.npy'))
    frozen(C/'D1.json',meta)
    print('D1+243 windows verified',time.monotonic()-t,rss())
def build():
    target=C/'D81'
    if not target.exists():
        stage=C/('D81.build.'+str(time.time_ns()))
        dw.build(BANK,stage,gm.encode)
        stage.rename(target)
    m=read(target/'manifest.json')
    assert m['source']==sha(Path(dw.__file__)) and m['bank']==dw.BANK_SHA
    for name,h in m['files'].items():assert sha(target/name)==h
    arrays={k:np.load(target/(k+'.npy'),mmap_mode='r') for k in [*dw.SHAPES,'anchor','observed_ticks']}
    anchor=arrays['anchor'];ticks=arrays['observed_ticks']
    assert np.array_equal(anchor,np.stack([dw.order(i) for i in range(16384)]))
    assert np.all(np.sort(anchor,axis=1)==np.arange(81))
    assert np.all(ticks[:,:,-1]==500+100*anchor.astype(int))
    gaps=np.diff(ticks,axis=-1);mask=ticks[:,:,:-1]>=0
    assert np.all((gaps[mask]>=50)&(gaps[mask]<=350)) and np.min(ticks)==-1
    coverage=[]
    for d in (1,8,32,81):
        h=hashlib.sha256()
        for start in range(0,len(anchor),128):
            ix=np.arange(start*d,(start+128)*d)
            for k,a in arrays.items():
                got=dw.take(a,d,ix)
                assert got.tobytes()==a[start:start+128,:d].tobytes()
                ix81=ix//d*81+ix%d
                assert got.tobytes()==dw.take(a,81,ix81).tobytes()
                h.update(got.tobytes())
        coverage.append(dict(level='G' if d==1 else d,donors=len(anchor),anchors_per_donor=d,windows=len(anchor)*d,
                             fraction=d/81,nested=True,sha256=h.hexdigest(),mean_history=(ticks[:,:d]>=0).sum()/len(anchor)/d))
    table(N/'coverage.csv',coverage)
    print('Verified nested cache',coverage[-1])
def overlap():
    def tag(t):return rawsha(np.ascontiguousarray(t[:9001],dtype='<f4'))
    bank=np.load(BANK,mmap_mode='r')
    donors=defaultdict(list)
    for i,a in enumerate(bank):donors[tag(a)].append(i)
    table(N/'donors.csv',[dict(donor=u,sha256=k) for k,ids in donors.items() for u in ids])
    records=[]
    for info in WORLDS.values():
        if info['split']!='TEST':continue
        p=OUT/'code/world_cache'/info['name']
        assert sha(p)==info['world']
        with np.load(p) as z:
            for u,t in enumerate(z['positions']):
                k=tag(t)
                records.append(dict(seed=info['seed'],panel=info['panel'],uid=u,sha256=k,matches=len(donors.get(k,[]))))
    assert len(records)==6144
    table(N/'overlap.csv',records)
    print('Exact bank duplicates on 180s float32 xyz',sum(r['matches']>0 for r in records))
if __name__=='__main__':
    {'d1':d1,'build':build,'overlap':overlap}[sys.argv[1]]()
