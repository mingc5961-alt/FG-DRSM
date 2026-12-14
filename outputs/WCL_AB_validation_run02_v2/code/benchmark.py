from v2_common import *
from time import perf_counter_ns
from threadpoolctl import threadpool_limits
from heads import weights_for
from cpu_benchmark import least_busy
def main():
 core=read(OUT/'timing_lock.json')['config']['core'] if (OUT/'timing_lock.json').exists() else least_busy();os.sched_setaffinity(0,{core})
 siblings=Path(f'/sys/devices/system/cpu/cpu{core}/topology/thread_siblings_list').read_text().strip()
 assert os.sched_getaffinity(0)=={core}
 folder=OUT/'benchmark';folder.mkdir(exist_ok=True)
 begin=time.monotonic();p.warm();traces=[];keys=[]
 for seed in range(821100,821103):
  for g in ('R16','M8'):
   w=world(g,seed)
   a=pd.read_csv(p.D/'module1_closed_loop'/f'{g}-{seed}-849.receipts.csv.gz')
   a=a[a.policy==p.load_service().policy.tag].sort_values('receipt')
   trace=[(int(r.uid),w.observe(int(r.uid),float(p.closed.SLOTS[r.tick]+p.closed.COST))) for r in a.itertuples()]
   traces.append((g,w,trace));keys.extend((seed,g,u,o.t) for u,o in trace)
 assert len(keys)==5094
 for src in ('0','L','E','EL'):weights_for(src)
 save(folder/'inputs.json',keys)
 arms=DESIGN['benchmark_arms']
 lock=freeze('timing_lock',[folder/'inputs.json',OUT/'inner.json',*D.glob('*.py'),*(OUT/'old_raw').glob('*.joblib'),A/'fit/trees.joblib',LOCK/'design.json'],dict(core=core,siblings=siblings,arms=arms,hardware=Path('/proc/cpuinfo').read_text().split('model name')[1].splitlines()[0]))
 print('physical core',core,'siblings',siblings,'cold_s',time.monotonic()-begin,'pss',pss(),flush=True)
 def call(name,g,w,trace):
  arm,ap=name.split('.');ap='ADAPT_CODEBOOK' if ap=='ADAPT' else ap
  h=Head(dict(row(method(arm),g),arm=arm,diagnostics=False));ns=[]
  for u,o in trace:
   t=perf_counter_ns();q=h.buy(u,o);choose_pair(w,h,u,q.center,ap);ns.append(perf_counter_ns()-t)
  return ns
 for name in arms:
  g,w,tr=traces[0];assert len(call(name,g,w,tr[:128]))==128
 for rep,order in enumerate([arms,arms[::-1],arms[12:]+arms[:12]]):
  for name in order:
   f=folder/f'{rep}-{name}.npy';rec=f.with_suffix('.json')
   if rec.exists() and f.exists() and read(rec)==dict(lock=lock,sha=sha(f)):continue
   stamps=np.array([ns for g,w,trace in traces for ns in call(name,g,w,trace)],dtype=np.int64)
   assert stamps.shape==(5094,) and np.all(stamps>0)
   tmp=f.with_suffix('.tmp')
   with tmp.open('wb') as fp:np.save(fp,stamps)
   tmp.replace(f);save(rec,dict(lock=lock,sha=sha(f)))
   print(now(),rep,name,len(stamps),pss(),flush=True)
 stats=[]
 for name in arms:
  a=np.concatenate([np.load(folder/f'{rep}-{name}.npy') for rep in range(3)])*1e-6
  assert len(a)==15282
  stats.append(dict(path=name,core=core,warm=128,n=len(a),P50=np.percentile(a,50),P95=np.percentile(a,95),P99=np.percentile(a,99),over10=(a>10).sum(),over20=(a>20).sum(),pss=pss(),peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
 assert sum(r['n'] for r in stats)==550152
 table(OUT/'latency.csv',stats)
if __name__=='__main__':
 with threadpool_limits(limits=1):main()
