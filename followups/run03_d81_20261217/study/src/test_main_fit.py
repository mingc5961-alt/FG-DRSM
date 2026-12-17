"""Parallel, read-only cross-check on existing FIT traces, no training inputs or TEST values."""
from main_study import *
def replay(path):
    o=read(path);j=o['job']
    assert j['stage']=='FIT' and j['seed']==9623005
    def find(job):
        assert job==j
        return path,path.with_suffix('.zst'),path.with_suffix('.npy.zst')
    checked=bind(audit_job,location=find,receipt=bind(receipt,location=find))
    r=checked(j,True)
    assert not ('F432' in r)
    s=r['hold']
    if j['mode']=='OPEN':
        assert len(r['curve']['events'])==9 and len(r['errors'])==6
        assert sum(r['strata']['turn%d'%x]['count'] for x in range(3))==s['n']
        assert r['curve']['events'][GRID.index(j['scale'])]==s['events']
    else:assert len(r['users'])==16
    z=v.encode(r)
    assert json.loads(zstandard.ZstdDecompressor().decompress(zstandard.ZstdCompressor(5).compress(z)))['job']==j
    return (j['arm'],j['mode'],r['prefix_hash'],len(z),s['n'])
if __name__=='__main__':
    with ProcessPoolExecutor(8,mp_context=mp.get_context('fork')) as pool:
        x=list(pool.map(replay,sorted((N/'staging/readback').glob('*.json'))))
    assert len(x)==10 and len(set(r[2] for r in x if r[1]=='OPEN'))==1
    for j in x:print(*j)
    print('FIT main independent audit successful')
