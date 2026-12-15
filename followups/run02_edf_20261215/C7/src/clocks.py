"""Run02 single-core timing with the new independent buy services."""
from service import *
import limits,transfer_watch,io,socket,resource
from time import perf_counter_ns
from threadpoolctl import threadpool_limits
folder=RES/'benchmark'
def traces():
 out=[];keys=[]
 tag=v.p.load_service().policy.tag
 for seed in range(821100,821103):
  for g in ('R16','M8'):
   w=world(g,seed)
   a=v.pd.read_csv(v.p.D/'module1_closed_loop'/f'{g}-{seed}-849.receipts.csv.gz')
   a=a[a.policy==tag].sort_values('receipt')
   trace=[(int(r.uid),w.observe(int(r.uid),float(v.p.closed.SLOTS[r.tick]+v.p.closed.COST))) for r in a.itertuples()]
   assert len(trace)==849
   out.append((w,trace))
   keys.extend((seed,g,u,o.t) for u,o in trace)
 assert len(keys)==5094 and v.digest(keys)==v.sha(v.OUT/'benchmark/inputs.json')
 if not (folder/'inputs.json').exists():v.save(folder/'inputs.json',keys)
 assert v.sha(folder/'inputs.json')==v.digest(keys)
 print('inputs',len(keys),v.digest(keys))
 return out
def call(arm,w,trace):
 h=Service(arm,1.)
 values=[]
 for u,o in trace:
  t=perf_counter_ns()
  q=h.buy(u,o)
  v.choose_pair(w,h,u,q.center,'32x32')
  values.append(perf_counter_ns()-t)
 return values
def hardware():
 return Path('/proc/cpuinfo').read_text().split('model name')[1].splitlines()[0]
def select():
 old=v.read(v.OUT/'timing_lock.json')['config'];assert old['core']==38
 f=folder/'hardware.json'
 while True:
  scores,busy=limits.ranks(5)
  # Do not switch cores following an interrupted run.
  if f.exists():core=v.read(f)['core']
  elif hardware()==old['hardware'] and 38 in os.sched_getaffinity(0) and max(busy[i] for i in limits.siblings(38))<=.05:core=38
  elif all(busy[i]<=.05 for i in limits.siblings(21)):core=21
  else:core=scores[0][1]
  if max(busy[i] for i in limits.siblings(core))<=.05 and limits.allowed():break
  time.sleep(10)
 os.sched_setaffinity(0,{core})
 assert os.sched_getaffinity(0)=={core}
 if not f.exists():
  v.save(f,dict(host=socket.gethostname(),core=core,hardware=hardware(),old=old,match_processor=hardware()==old['hardware'],same_core=core==38,
    siblings=limits.siblings(core),initial_busy=busy,resources=limits.resource(),utc=v.now(),platform=platform.platform(),kernel=os.uname().release))
 return core
def measure():
 assert not transfer_watch.locks() and v.read(AUD/'public_check.json')['count']==656
 assert v.read(AUD/'anchor.json')['ok']
 files=traces()
 arms=['C7',]
 for arm in arms:resident(arm)
 core=select()
 orders=[arms,arms[::-1],arms[1:]+arms[:1]]
 cfg=dict(core=core,orders=orders,warm=128,traces=6,calls=5094,precision='CPU float32',batch=1,prelock=v.sha(RES/'prelock.json'),
  hardware=v.sha(folder/'hardware.json'),inputs=v.sha(folder/'inputs.json'),env=v.sha(AUD/'packages.txt'))
 lock=folder/'timing_lock.json'
 if not lock.exists():v.save(lock,cfg)
 assert v.read(lock)==cfg
 lid=v.sha(lock)
 old=limits.threads()
 print('core',core,'sibling CPUs',limits.siblings(core),'loaded PSS',v.pss())
 for arm in arms:
  assert len(call(arm,files[0][0],files[0][1][:128]))==128
 for rep,order in enumerate(orders):
  for arm in order:
   f=folder/f'{rep}-{arm}.npy';rec=f.with_suffix('.json')
   if rec.exists():
    a=v.read(rec)
    assert a['lock']==lid and v.sha(f)==a['sha'] and a['checksum']==v.digest({k:x for k,x in a.items() if k!='checksum'})
    continue
   assert not transfer_watch.locks() and os.sched_getaffinity(0)=={core}
   start=v.now();t=limits.cpu();loads=[];stamps=[]
   for w,trace in files:
    assert not transfer_watch.locks()
    before=limits.cpu()
    stamps.extend(call(arm,w,trace))
    utilisation=limits.load_since(before)
    loads.append({str(k):utilisation[k] for k in limits.siblings(core)})
   end=v.now()
   stamps=np.asarray(stamps,dtype=np.int64)
   assert stamps.shape==(5094,) and (stamps>0).all()
   b=io.BytesIO();np.save(b,stamps);v.write(f,b.getvalue())
   obj=dict(lock=lid,sha=v.sha(f),pss=v.pss(),rss_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,start=start,end=end,
            loads=loads,resources=limits.resource(),cpu_binding=list(os.sched_getaffinity(0)),threads=old)
   v.save(rec,dict(obj,checksum=v.digest(obj)))
   print(end,rep,arm,len(stamps),obj['pss'])
 summary=[]
 for arm in arms:
  a=np.concatenate([np.load(folder/f'{rep}-{arm}.npy') for rep in range(3)])*1e-6
  mem=[v.read(folder/f'{rep}-{arm}.json') for rep in range(3)]
  assert len(a)==15282
  z=dict(arm=arm,core=core,warm=128,n=len(a),P50_ms=np.percentile(a,50),P95_ms=np.percentile(a,95),P99_ms=np.percentile(a,99),
         pss_bytes=max(x['pss'] for x in mem),peak_KiB=max(x['rss_peak_kib'] for x in mem),
         max_sibling_busy=max(x[str(c)] for m in mem for x in m['loads'] for c in limits.siblings(core) if c!=core))
  z.update(overlap(z['P95_ms']/1000.,v.sensing_starts(849)+v.p.closed.COST))
  summary.append(z)
 print(summary)
 v.table(RES/'latency.csv',summary)
if __name__=='__main__':
 with threadpool_limits(limits=1):
  if 'inputs' in sys.argv:traces()
  else:measure()
