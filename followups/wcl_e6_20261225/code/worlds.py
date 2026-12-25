from evaluate import *
from register import fp,mapping
def create(j):
    g,s=j
    f=cache/'world_cache'/f'physical-v1-{s}-{g}.npz'
    marker=f.with_suffix('.json')
    if f.exists() and marker.exists() and sha(f)!=read(marker)['sha']:
        f.rename(f.with_suffix(f'.old{time.time_ns()}'))
    make=types.FunctionType(v.world_for.__code__,dict(v.world_for.__globals__,__file__=str(cache/'engine.py')))
    w=make(g,s)
    assert w.positions.shape==(16,9551,3) and np.isfinite(w.positions).all()
    assert w.groups==[v.engine.GROUPS[i] for i in mapping(s)[g]]
    info=dict(panel=g,seed=s,sha=sha(f),physical=v.stress.physical_hash(w),tracks=[fp(x) for x in w.positions])
    if marker.exists():
        ex=read(marker);assert ex['physical']==info['physical']
    save(marker,info);return info
def main():
    assert read(cfg/'check.lock.json')['choices']==sha(cfg/'choices.lock.json')
    reg=read(cfg/'seeds.json')
    assert reg['mappings']==[mapping(s) for s in DATA['TEST']]
    hist=v.rows(cfg/'historical_worlds.csv')
    seen={x for r in hist for x in r['tracks'].split()}|set(read(cfg/'bank.json')['tracks'])
    used={r['physical'] for r in hist};cur={}
    fresh=batch('TEST_physics',create,[(g,s) for s in DATA['TEST'] for g in P],12)
    for r in fresh:
        assert r['physical'] not in used and len(set(r['tracks']))==16
        used.add(r['physical'])
        for j,x in enumerate(r['tracks']):
            assert x not in seen and cur.setdefault(x,(r['seed'],j))==(r['seed'],j)
    assert len(fresh)==384
    table(cfg/'test_worlds.csv',[dict(r,tracks=' '.join(r['tracks'])) for r in fresh])
    seal(cfg/'worlds.lock.json',dict(seeds=sha(cfg/'seeds.json'),check=sha(cfg/'check.lock.json'),physical=sha(cfg/'test_worlds.csv'),unique_tracks=len(cur),comparators=len(seen)))
    log('independent worlds verified',len(fresh),'trajectories',len(cur))
if __name__=='__main__':main()
