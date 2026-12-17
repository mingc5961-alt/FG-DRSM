"""One logical CPU, one active process at a time. Disk IO and observation creation excluded."""
from run03_service import *
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp
from threadpoolctl import threadpool_info
from time import perf_counter_ns
folder=N/'timing'
inputs=OUT/'benchmark/inputs.json'
EXPECTED='97e1303d7b10def0513baf76bcb41a6a08ce28f246f5d98e5f5344bd13e394ce'
def cpu_stat():
    data={}
    for line in Path('/proc/stat').read_text().splitlines():
        name,*x=line.split()
        if not name.startswith('cpu') or not name[3:].isdigit():continue
        nums=list(map(int,x[:8]));data[int(name[3:])]=(sum(nums),nums[3]+nums[4])
    return data
def load_since(old):
    now=cpu_stat()
    return {i:1-(now[i][1]-idle)/max(1,now[i][0]-total) for i,(total,idle) in old.items()}
def siblings(i):
    data=Path(f'/sys/devices/system/cpu/cpu{i}/topology/thread_siblings_list').read_text().strip()
    out=[]
    for item in data.split(','):
        ns=list(map(int,item.split('-')));out.extend(range(ns[0],ns[-1]+1))
    return out
def core_for_run():
    f=folder/'hardware.json'
    if f.exists():
        old=read(f)
        assert old['core'] in os.sched_getaffinity(0) and old['siblings']==siblings(old['core'])
        return old['core']
    before=cpu_stat();time.sleep(5);busy=load_since(before)
    core=min(os.sched_getaffinity(0),key=lambda i:(max(busy[j] for j in siblings(i)),sum(busy[j] for j in siblings(i)),i))
    save(f,dict(core=core,siblings=siblings(core),busy={str(i):busy[i] for i in busy},utc=v.now(),
        model=next(x.split(':')[1].strip() for x in Path('/proc/cpuinfo').read_text().splitlines() if x.startswith('model name'))))
    return core
def traces():
    assert sha(inputs)==EXPECTED
    original=read(inputs)
    rebuilt=[];out=[]
    tag=v.p.load_service().policy.tag
    for s in range(821100,821103):
        for g in PANELS:
            w=world(g,s,'timing')
            df=v.pd.read_csv(v.p.D/'module1_closed_loop'/f'{g}-{s}-849.receipts.csv.gz')
            rows_=df[df.policy==tag].sort_values('receipt')
            trace=[(int(r.uid),w.observe(int(r.uid),float(v.p.closed.SLOTS[r.tick]+v.p.closed.COST))) for r in rows_.itertuples()]
            assert len(trace)==849
            rebuilt.extend([s,g,u,o.t] for u,o in trace)
            out.append((w,trace))
    assert original==rebuilt and len(rebuilt)==5094 and digest(rebuilt)==EXPECTED
    return out
def call(arm,item,n=None):
    w,trace=item
    cls=factory(arm)
    a=arm.split('-')[0]
    h=cls(dict(arm=a,method=a),1.)
    duration=[]
    for u,o in trace[:n]:
        start=perf_counter_ns()
        q=h.buy(u,o)
        v.choose_pair(w,h,u,q.center,'32x32')
        duration.append(perf_counter_ns()-start)
    assert not Guard.hits
    return duration
def measure(arm,rep,core,lock):
    global samples
    f=folder/f'{rep}-{arm}.npy'
    os.sched_setaffinity(0,{core})
    if 'samples' not in globals():
        samples=traces()
        factory(arm)
        assert len(call(arm,samples[0],128))==128
    assert os.sched_getaffinity(0)=={core} and all(t['num_threads']==1 for t in threadpool_info())
    times=[];loads=[];start=v.now()
    for item in samples:
        before=cpu_stat()
        times.extend(call(arm,item))
        delta=load_since(before)
        loads.append({str(i):delta[i] for i in siblings(core)})
    x=np.asarray(times,dtype='<i8')
    assert x.shape==(5094,) and x.min()>0
    buf=io.BytesIO();np.save(buf,x);write(f,buf.getvalue())
    obj=dict(arm=arm,utc=start,end=v.now(),rep=rep,lock=lock,core=core,loads=loads,pss=v.pss(),rss=rss(),sha=sha(f))
    save(f.with_suffix('.json'),dict(obj,checksum=digest(obj)))
    return obj['end']
def main():
    folder.mkdir(exist_ok=True)
    core=core_for_run()
    order=[CORE,CORE[::-1],CORE[1:]+CORE[:1]]
    versions=signed([P/'timing.py',P/'run03_service.py',P/'study_config.py',N/'world_inputs.csv',N/'cpu_e5.env',inputs,
                    *[mdl(a)/f for a in CORE if a.startswith('C') for f in ('model.safetensors','inner.json')]])
    lock=frozen(folder/'timing_lock.json',dict(core=core,orders=order,versions=versions,env=sha(H/'log/cpu_freeze.txt'),
        hardware=sha(folder/'hardware.json'),warm=128,rep_calls=5094,precision='float32',batch=1))
    pools={arm:ProcessPoolExecutor(1,mp_context=mp.get_context('fork')) for arm in CORE}
    try:
        for i,seq in enumerate(order):
            for arm in seq:
                f=folder/f'{i}-{arm}.npy';meta=f.with_suffix('.json')
                if not meta.exists():print(pools[arm].submit(measure,arm,i,core,lock).result(),arm,i,flush=True)
                a=read(meta)
                assert a['lock']==lock and a['sha']==sha(f) and digest({k:v for k,v in a.items() if k!='checksum'})==a['checksum']
    finally:
        for p in pools.values():p.shutdown()
    summary=[]
    for arm in CORE:
        y=np.concatenate([np.load(folder/f'{i}-{arm}.npy') for i in range(3)])*1e-6
        meta=[read(folder/f'{i}-{arm}.json') for i in range(3)]
        assert len(y)==15282
        summary.append(dict(arm=arm,core=core,n=len(y),warm=128,P50_ms=np.percentile(y,50),P95_ms=np.percentile(y,95),
                      P99_ms=np.percentile(y,99),pss_bytes=max(x['pss'] for x in meta),rss_peak_mib=max(x['rss'] for x in meta),
                      sibling_max=max((b[str(j)] for a in meta for b in a['loads'] for j in siblings(core) if j!=core),default=0)))
    table(N/'latency.csv',summary)
if __name__=='__main__':main()
