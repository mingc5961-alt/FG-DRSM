from panel import *
import time,psutil
from collections import defaultdict
from functools import wraps
import service
proc=psutil.Process()
allowed=proc.cpu_affinity();proc.cpu_affinity([allowed[-1]])
from threadpoolctl import threadpool_limits
threads=threadpool_limits(1)
mode=sys.argv[1]
if mode=='chronos':
    sys.path.insert(0,str(W/'raw180'))
    import raw_native as raw
    import torch
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    cp=Path('D:/低空论文/routeclock_platform_20261113/.cache/huggingface/hub/models--amazon--chronos-2/snapshots/29ec3766d36d6f73f0696f85560a422f50e8498c')
    assert raw.sha_file(cp/'model.safetensors')==raw.BASE_SHA
    net=raw.BaseModel(cp,1)
    sys.path.insert(0,str(D.parent/'V3融合验证_20261207'))
    from run_v3 import Gate
from time import perf_counter_ns
times=defaultdict(float);rows=[]
def timed(label,fn):
    @wraps(fn)
    def inner(*args,**kwargs):
        a=perf_counter_ns();x=fn(*args,**kwargs);times[label]+=(perf_counter_ns()-a)/1e6;return x
    return inner
def watch(mod,key,label):setattr(mod,key,timed(label,getattr(mod,key)))
for mod,key,label in [(m.rc,'update_posterior','IMM'),(m,'forecast','IMM'),(m.settled,'lookup','local'),(m.legacy.base,'corrected','local'),(m,'old_external','external'),(m.rc,'external_packet','external'),(m.phase,'closes','external'),(m.phase,'locate','external'),(service,'deadlines','tube')]:watch(mod,key,label)
if mode=='chronos':
    class Four(Gate):
        def update(self,t,p,native,external,local):
            return self.choose(t,p,np.stack([native,local,external,fourth]))
    watch(Four,'update','gate')
else:watch(m.GateState,'update','gate')
for scene,seed in [('R16',819974),('M8',819975)]:
    w=m.closed.world_for(scene,seed); svc=service.V5Service(849); hist=defaultdict(list)
    for i,tick in enumerate(m.closed.calendar(849)[:560]):
        uid=i%16;t=float(m.closed.SLOTS[tick]+m.closed.COST);o=w.observe(uid,t)
        if mode=='chronos' and not hist[uid]:svc.tracks[uid].old_gate=Four(0,metric='position')
        times.clear(); start=perf_counter_ns()
        if mode=='chronos':
            b=perf_counter_ns();hist[uid].append(o)
            ctx=raw.context(np.array([a.t for a in hist[uid]]),np.stack([a.position for a in hist[uid]]),t)
            fourth=raw.forecast(net.batch([ctx])[0],o)[0];times['chronos']=(perf_counter_ns()-b)/1e6
        svc.buy(uid,o);elapsed=(perf_counter_ns()-start)/1e6
        if i>=32:rows.append(dict(total=elapsed,other=max(0,elapsed-sum(times.values())),rss=proc.memory_info().rss/2**20,**times))
d=pd.DataFrame(rows).fillna(0);assert len(d)>=1000
ans=[]
for k in d.columns:
    if k!='rss':ans.append(dict(mode=mode,component=k,n=len(d),mean_ms=d[k].mean(),p50_ms=d[k].median(),p95_ms=d[k].quantile(.95),rss_median_MiB=d.rss.median(),rss_peak_MiB=d.rss.max(),cpu_id=allowed[-1]))
pd.DataFrame(ans).to_csv(D/f'latency_{mode}.csv',index=False)

