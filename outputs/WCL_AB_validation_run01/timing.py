from simulation import *
from development import row
from concurrent.futures import ProcessPoolExecutor
import time,resource,gzip
def native(x):
    if isinstance(x,np.generic):return x.item()
    raise TypeError(type(x))
def one(b):
    path=D/'timing'/str(b)
    if path.with_suffix('.json').exists():return
    start=time.process_time();wall=time.perf_counter()
    r=dict(row('F','R16',b),mode='CLOSED',schedule='EDF',delay='ZERO',aperture='32x32',amc='ARCHIVE',pilot='ARCHIVE',load_mbps='650',shift='NONE')
    a,events,slots=run(r,9613000,1.,True)
    with gzip.open(path.with_suffix('.json.gz'),'wt') as f:json.dump((a,events),f,default=native)
    np.savez_compressed(path.with_suffix('.npz'),segments=slots)
    rec=dict(budget=b,seed=9613000,cpu_s=time.process_time()-start,wall_s=time.perf_counter()-wall,
      rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,compressed_bytes=path.with_suffix('.json.gz').stat().st_size,
      sample_slot_bytes=path.with_suffix('.npz').stat().st_size)
    p.jsonwrite(path.with_suffix('.json'),rec);print(rec,flush=True)
if __name__=='__main__':
    (D/'timing').mkdir(exist_ok=True);p.warm()
    bs=[433,640,849,1440,2880,5760]
    with ProcessPoolExecutor(6) as pool:list(pool.map(one,bs[::-1]))
    tab=pd.DataFrame([json.loads((D/f'timing/{b}.json').read_bytes()) for b in bs])
    tab.to_csv(D/'timing.csv',index=False)
