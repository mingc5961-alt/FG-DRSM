from methods import *
def quant(raw,alpha):
    return np.minimum(10.,np.floor(np.maximum(raw,0)*alpha*50+1e-8)/50)
def sums(L,d):
    n=len(d);ev=d>L+1e-8;T=np.minimum(L,d)
    assert len(L)==n and np.isfinite(L).all() and np.isfinite(d).all() and np.all((d>=0)&(d<=10))
    return dict(N=n,events=int(ev.sum()),T=float(T.sum()),D=float(d.sum()),L=float(L.sum()),U=float((L-T).sum()),O=float((d-T).sum()),zero=int((d==0).sum()))
def wf(g,s):
    if s in DATA['TEST']:
        assert (cfg/'check.lock.json').exists() and (cfg/'worlds.lock.json').exists()
        return cache/'world_cache'/f'physical-v1-{s}-{g}.npz'
    return v.worldfile(g,s)
@lru_cache(2)
def world(g,s):
    if s not in DATA['TEST']:return load(g,s)[0]
    f=wf(g,s);h=read(f.with_suffix('.json'))
    assert f.exists() and h['sha']==sha(f)
    make=types.FunctionType(v.world_for.__code__,dict(v.world_for.__globals__,__file__=str(cache/'engine.py')))
    w=make(g,s)
    assert v.stress.physical_hash(w)==h['physical']
    return w
def qmap(phase):
    if phase in ('dev','fixed','flight'):return {}
    return {k:x for k,x in read(cfg/'cal.lock.json')['q'].items() if x is not None}
def assert_fixed(z):
    for arm in ('NOE','SEL_KEEP','DUP','SHUF','SHUF1','SHUF2','SHUF3','SHUF4','SHUF_L','SHUF_E'):
        if arm not in z:continue
        mask=1 if arm in ('NOE','SHUF_E') else 2 if arm=='SHUF_L' else 3
        same=(z['reject']&mask)==0
        if arm+'__matched' in z:
            assert np.all(z[arm+'__attempt']==(~same).astype(int))
            same|=z[arm+'__matched']==0
        assert np.array_equal(z['F'][same],z[arm][same]),arm
def arrays(e,names):
    out={name:np.array([r['raws'][name] for r in e]) for name in names}
    for k in ('uid','t','L','branch','center','input_sha','dw','lw','ids'):
        if k in e[0]:out[k]=np.array([r[k] for r in e])
    for k in set().union(*(r['mechanism'].keys() for r in e)):
        out[k]=np.array([r['mechanism'].get(k,0) for r in e])
    for a in e[0]['matches']:
        for k in set().union(*(r['matches'][a].keys() for r in e)):
            out[a+'__'+k]=np.array([r['matches'][a].get(k,-1 if k.startswith('donor') and '_' not in k else 0) for r in e])
    return out
def summary(z,arm,alpha):
    y=sums(z['L'],quant(z[arm],alpha))
    y['available_n']=int((z['available']>0).sum())
    if arm in SIMPLE:
        y.update(fallback=int((z['route']==0).sum()),routes=int(z['route'].sum()))
        for k in ['ne','eq','capped','qdiff','first_mass','nroute','oldback']:
            if k in z:y[k]=float(z[k].sum())
    if arm+'__attempt' in z:
        for k in ['attempt','matched']:y[k]=int(z[arm+'__'+k].sum())
        for k in z:
            if k.startswith(arm+'__') and k.endswith(('_rms','_spread')):y[k.split('__')[1]]=float(z[k].sum())
    return y
def eventrun(g,s,mode,names,qs,alpha,validate=False):
    c,r=spec(g,s,mode)
    r.update(seed=s,geom='F',methods=names,qs=qs,world=world(g,s),validate=validate)
    a,e,_=v.simulate(c,str(s),r,alpha,False)
    assert len(e)==849 and a['eligible']==a['issued']==803 and all(('L' in x)==(i<803) for i,x in enumerate(e))
    assert len({(x['uid'],x['t']) for x in e})==849
    z=arrays(e[:803],names)
    np.testing.assert_array_equal(quant(z[names[0]],alpha),[x['d'] for x in e[:803]])
    u=summary(z,names[0],alpha)
    assert abs(u['T']-a['effective'])<1e-7 and u['events']==a['events']
    return z,dict(centers=a['centers'],prefix_hash=a['prefix_hash'],delay_s=float(a['delay_s']))
def opath(phase,g,s):
    return cache/phase/f'{g}-{s}-OPEN.npz'
def open_job(j):
    phase,g,s=j
    qs=qmap(phase)
    names=FIX+SIMPLE if phase=='dev' else FIX if phase=='fixed' else tuple(a for a in ARMS if a in qs or a in SIMPLE)
    f=opath(*j)
    ref=sha(wf(g,s).with_suffix('.json'))
    vs=digest([sig(),phase,g,s,qs,names,ref])
    fi=f.with_suffix('.json')
    if fi.exists() and f.exists() and read(fi)['v']==vs and read(fi)['sha']==sha(f):return read(fi)
    z,r=eventrun(g,s,'OPEN',names,qs,.8,phase=='dev')
    if phase in ('dev','fixed'):assert_fixed(z)
    if phase=='dev':
        c,cfg0=spec(g,s,'OPEN');cfg0.update(world=world(g,s))
        a,e,_=v.simulate(c,str(s),cfg0,.8,False)
        assert all(a[k]==r[k] for k in ['centers','prefix_hash'])
        for k in ['uid','t','L','center','input_sha']:np.testing.assert_array_equal(z[k],[x[k] for x in e[:803]])
        np.testing.assert_array_equal(z['F'],[x['raw'] for x in e[:803]])
    npfile(f,**z)
    r.update(v=vs,sha=sha(f),panel=g,seed=s,phase=phase,n=803)
    save(fi,r)
    return r
def get_open(phase,g,s):
    f=opath(phase,g,s)
    assert read(f.with_suffix('.json'))['sha']==sha(f)
    with np.load(f,allow_pickle=False) as d:return {k:d[k] for k in d.files}
def edf_job(j):
    phase,g,s,arm,alpha=j
    qs=qmap(phase);f=cache/phase/f'{g}-{s}-EDF-{arm}-{alpha:.2f}.json'
    ver=digest([sig(),phase,g,s,arm,alpha,qs,sha(wf(g,s).with_suffix('.json'))])
    def compute():
        z,t=eventrun(g,s,'EDF',[arm],qs,alpha)
        return dict(**summary(z,arm,alpha),**t,phase=phase,panel=g,seed=s,arm=arm,alpha=alpha,mode='EDF',origin='E6')
    return snapshot(f,ver,compute)
def oj(phase):return [(phase,g,s) for s in DATA[phase] for g in P]
