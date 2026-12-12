from development import *
from cpu_benchmark import least_busy
import heads
from threadpoolctl import threadpool_limits
from time import perf_counter_ns as now
def latency():
    p.warm()
    core=least_busy();os.sched_setaffinity(0,{core})
    traces=[]
    for seed in range(821100,821103):
        for g in ['R16','M8']:
            w=world_for(g,seed)
            a=pd.read_csv(p.D/'module1_closed_loop'/f'{g}-{seed}-849.receipts.csv.gz')
            a=a[a.policy==p.load_service().policy.tag].sort_values('receipt')
            traces.append((g,[(int(r.uid),w.observe(int(r.uid),float(p.closed.SLOTS[r.tick]+p.closed.COST))) for r in a.itertuples()]))
    assert sum(len(x) for _,x in traces)==5094
    trees=joblib.load(FIT/'trees.joblib')
    out=D/'latency';out.mkdir(exist_ok=True)
    stats=[]
    for m in 'F Q K KS DQ CQR CM ZB NM'.split():
        fn=out/(m+'.npz')
        if not fn.exists():
            h=Head(row(m,'R16'),trees=trees)
            for u,o in traces[0][1][:128]:h.buy(u,o)
            stamps=[]
            for rep in range(3):
                for g,trace in traces:
                    h=Head(row(m,g),trees=trees)
                    for u,o in trace:
                        a=now();h.buy(u,o);stamps.append(now()-a)
                print(m,rep+1,len(stamps),flush=True)
            with fn.with_suffix('.tmp').open('wb') as fp:np.savez(fp,ms=np.array(stamps)*1e-6,core=core,rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,load=os.getloadavg())
            fn.with_suffix('.tmp').replace(fn)
        with np.load(fn) as z:
            a=z['ms'];assert len(a)==15282
            stats.append(dict(method=m,core=int(z['core']),warm=128,n=len(a),P50=np.percentile(a,50),P95=np.percentile(a,95),
                P99=np.percentile(a,99),over10=(a>10).sum(),over20=(a>20).sum(),peak_process_KiB=int(z['rss']),load1=z['load'][0]))
    pd.DataFrame(stats).to_csv(D/'latency.csv',index=False)
if __name__=='__main__':
    with threadpool_limits(limits=1):latency()
