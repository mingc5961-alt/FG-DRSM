"""Read-only physical input audit. No predictions, training or TEST outcomes."""
import os,sys,json,hashlib,csv
from pathlib import Path
sys.path[:0]=[os.environ['OUT']+'/code',os.environ['KIT']+'/tools']
import v2_common as v
from ledger import arrivals
import check_run02 as ck
import numpy as np
from functools import lru_cache
new=Path(os.environ['NEW'])
def arrival_sha(seed):
    times,packet=arrivals(int(seed),650)
    h=hashlib.sha256(np.array([packet],dtype='<f8').tobytes())
    for ts in times:
        h.update(np.asarray([len(ts)],dtype='<i8').tobytes())
        h.update(np.asarray(ts,dtype='<f8').tobytes())
    return h.hexdigest()
def run():
    m,_=ck.ref_files(Path(os.environ['E']))
    out=[]
    known=lru_cache(None)(arrival_sha)
    for k,x in sorted(m.items()):
        seed,panel=k[:-4].split('-')[-2:]
        f=v.worldfile(panel,int(seed))
        assert f.name==k and f.is_file() and v.sha(f)==x['sha'],k
        w=v.world_for(panel,int(seed))
        physical=v.stress.physical_hash(w)
        assert w.positions.shape==(16,len(w.times),3) and len(w.times)>=9001 and np.allclose(w.times,np.arange(len(w.times))*.02,rtol=0,atol=1e-10) and np.isfinite(w.positions).all()
        if x['split']!='timing':
            assert physical==x['world'] and list(w.groups)==x['groups']
        out.append(dict(split=x['split'],seed=seed,panel=panel,world=x['sha'],physical=physical,
                        groups=v.digest(list(w.groups)),arrivals=known(int(seed)),name=k))
        if len(out)%100==0:print(len(out),flush=True)
    assert len(out)==710
    v.table(new/'world_inputs.csv',out)
    print('SHA 704+6; physical and group reference 704; arrival hashes for 355 seeds',v.sha(new/'world_inputs.csv'))
if __name__=='__main__':run()
