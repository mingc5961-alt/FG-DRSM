"""Read verified fixed-observation receipts and fill missing operating points only."""
import os, sys, functools, itertools
from pathlib import Path
from types import FunctionType
from e5base import sha, read, write, grid, issue, measures, receipt, work
import numpy as np
E4, E5=map(lambda k:Path(os.environ[k]),('E4','E5'))
cfg=read('config/design.json')
plan=read('config/plan.json')
panels=plan['panels']
arms=plan['arms']
assert cfg==read(E4/'config/design.json') and grid==cfg['grid']
assert cfg['base']==sha(E5/'config/design.json')
assert cfg['seeds']==read(E5/'config/design.json')['seeds']
assert cfg['bootstrap']==[10000,20261220]
assert not any(os.environ.get(k) for k in ('CUDA_VISIBLE_DEVICES','PYTHONOPTIMIZE'))
assert __debug__
sys.path.insert(0,os.environ['OUT']+'/code')
import v2_common as v
clocks={r['path']:float(r['P95'])/1000 for r in v.rows(v.OUT/'latency.csv')}
def seeds(stage):
    start,count=cfg['seeds'][stage]
    return range(start,start+count)
def archive(stage,b,g,s,a):
    folder='open' if stage=='TUNE' else stage
    if b in (433,849):
        return E5/f'cache/{folder}/{g}-{s}-{b}-OPEN-all.json'
    return E4/f'cache/{a}/{folder}/{g}-{s}-{b}-OPEN.json'
def extra(stage,b,g,s,a):
    return Path(f'cache/{stage}/{g}-{s}-{b}-OPEN-{a}.json')
def original(stage,b,g,s,a):
    path=archive(stage,b,g,s,a)
    rows=[x for x in receipt(path) if x['arm']==a]
    assert rows and len(set(x['alpha'] for x in rows))==len(rows),path
    for x in rows:
        assert (x['split'],x['budget'],x['panel'],x['seed'],x['mode'],x['delay_ms'])==(stage,b,g,s,'OPEN',0),path
        assert x['N']==cfg['slots'][str(b)]['n'] and 0<=x['events']<=x['N']
        assert abs(x['T']+x['U']-x['L'])<1e-7 and abs(x['T']+x['O']-x['D'])<1e-7
    return {x['alpha']:x for x in rows}
@functools.lru_cache(1)
def world(g,s):
    if s<9760000:
        p=v.worldfile(g,s)
        meta=read(p.with_suffix('.json'))
        assert sha(p)==meta['sha']
        w=v.world(g,s)
        assert v.stress.physical_hash(w)==meta['world']
    else:
        root=E5/'cache/engine'
        p=root/'world_cache'/f'physical-v1-{s}-{g}.npz'
        meta=read(p.with_suffix('.json'))
        assert sha(p)==meta['sha']
        fn=FunctionType(v.world_for.__code__,dict(v.world_for.__globals__,__file__=str(root/'engine.py')))
        w=fn(g,s)
        assert v.stress.physical_hash(w)==meta['physical']
    return w
def compare(x,y):
    for k in ('arm','panel','budget','mode','split','seed','alpha','events','N','zero'):
        assert x[k]==y[k],(k,x,y)
    for k in ('D','T','L','O','U'):
        assert abs(x[k]-y[k])<1e-7,(k,x,y)
def replay(task):
    stage,b,g,s,names=task
    mem=[]; life={}; ref=None
    w=world(g,s)
    for a in names:
        c=dict(panel=g,arm=a,mode='OPEN',budget=str(b),aperture='32x32',bank='NATIVE',block='B1_MAIN',shift='NONE')
        r=v.config(c,clocks)
        r.update(world=w,diagnostics=True,memo=mem,lifetimes=life)
        totals,e,_=v.simulate(c,s,r,1.)
        n=cfg['slots'][str(b)]['n']
        assert len(e)==b and totals['issued']==totals['eligible']==n and totals['delay_s']==0
        assert all(x['uid']==i%16 and ('L' in x)==(i<n) for i,x in enumerate(e))
        signature=v.digest([(x['uid'],x['t'],x['input_sha'],x['center'],x.get('L')) for x in e])
        if ref is None:ref=signature
        assert signature==ref
        raw=np.array([x['raw'] for x in e[:n]])
        l=np.array([x['L'] for x in e[:n]])
        assert np.isfinite(raw).all() and np.isfinite(l).all()
        np.testing.assert_array_equal(issue(raw,1.),[x['d'] for x in e[:n]])
        old=original(stage,b,g,s,a)
        rows=[]
        for k,d in zip(grid,issue(raw,np.array(grid)[:,None])):
            x=dict(split=stage,panel=g,seed=s,budget=b,mode='OPEN',arm=a,alpha=k,delay_ms=0.,
                   open_signature=signature,**measures(d,l))
            if k in old:compare(x,old[k])
            if k==1.:
                assert x['events']==totals['events'] and abs(x['T']-totals['effective'])<1e-7
            rows.append(x)
        assert set(old)<=set(grid)
        receipt(extra(stage,b,g,s,a),rows)
    return 0
def fill(stage,required,workers):
    jobs=[]
    for b,items in required.items():
        for s,g in itertools.product(seeds(stage),panels):
            need=[]
            for a,ks in items.items():
                if not ks:continue
                old=original(stage,b,g,s,a)
                if set(ks)<=set(old):continue
                p=extra(stage,b,g,s,a)
                if Path(str(p)+'.sha').exists():
                    more={r['alpha']:r for r in receipt(p)}
                    assert set(more)==set(grid)
                    for k,x in old.items():compare(x,more[k])
                else:need.append(a)
            if need:jobs.append((stage,b,g,s,need))
    print(stage,'missing world/budget replays:',len(jobs),'workers:',workers,flush=True)
    if jobs:
        v.p.warm()
        work(replay,jobs,min(workers,len(jobs)))
