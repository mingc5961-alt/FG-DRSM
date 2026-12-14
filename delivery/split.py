"""Post-lock split profile of real paid observations. Original deployment clocks remain frozen."""
import sys,os,inspect,textwrap,time
from pathlib import Path
dest=Path(__file__).resolve().parent/'timings'
dest.mkdir(exist_ok=True)
os.sched_setaffinity(0,{38})
sys.path.insert(0,os.environ['OUT']+'/code')
from v2_common import *
from threadpoolctl import threadpool_limits
from heads import weights_for
import heads
def measured():
 s=textwrap.dedent(inspect.getsource(Head.buy))
 for start,stop in [('mu,var=tr.update_kf(o.t,o.position)','k0=stamp();mu,var=tr.update_kf(o.t,o.position);k1=stamp()'),('(plan,_),choice,c=tr.paid(o,True,False,True)','(plan,_),choice,c=tr.paid(o,True,False,True);k2=stamp()'),('self.raw=h','self.raw=h;self.split=(k1-k0,k2-k1,stamp()-k2)')]:
  assert s.count(start)==1
  s=s.replace(start,stop)
 env=dict(vars(heads),stamp=time.perf_counter_ns);exec(s,env)
 return env['buy']
def main():
 print(now(),os.sched_getaffinity(0),flush=True)
 assert sha(OUT/'final_lock.json')==read(OUT/'accepted.json')['version']
 p.warm();weights_for('EL')
 tr=[];keys=[]
 for seed in range(821100,821103):
  for panel in ('R16','M8'):
   w=world(panel,seed)
   frame=pd.read_csv(p.D/'module1_closed_loop'/f'{panel}-{seed}-849.receipts.csv.gz')
   frame=frame[frame.policy==p.load_service().policy.tag].sort_values('receipt')
   seq=[(int(r.uid),w.observe(int(r.uid),float(p.closed.SLOTS[r.tick]+p.closed.COST))) for r in frame.itertuples()]
   tr.append((panel,w,seq));keys.extend([[seed,panel,u,o.t] for u,o in seq])
 assert keys==read(OUT/'benchmark/inputs.json') and len(keys)==5094
 buy=measured();clock=time.perf_counter_ns
 names=['F.32x32','K.32x32','Q.32x32','SL.32x32','SE.32x32','DQ.32x32','F.ADAPT']
 def run(name,g,w,seq):
  arm,ap=name.split('.');ap='ADAPT_CODEBOOK' if ap=='ADAPT' else ap
  h=Head(dict(row(method(arm),g),arm=arm,diagnostics=False));ns=[]
  for u,o in seq:
   t=clock();q=buy(h,u,o);a=clock();pair=choose_pair(w,h,u,q.center,ap);b=clock()
   ns.append([*h.split,b-a,b-t,*pair])
  return ns
 g,w,seq=tr[0]
 for name in names:assert len(run(name,g,w,seq[:128]))==128
 groups=[names,names[::-1],names[3:]+names[:3]]
 sign0=digest([sha(Path(__file__)),sha(OUT/'final_lock.json'),sha(OUT/'benchmark/inputs.json')])
 for i,arms in enumerate(groups):
  for name in arms:
   f=dest/f'{i}-{name}.npy';tag=f.with_suffix('.json')
   if tag.exists() and f.exists() and read(tag)==dict(lock=sign0,sha=sha(f)):continue
   x=np.array([item for g,w,seq in tr for item in run(name,g,w,seq)],dtype=np.int64)
   assert x.shape==(5094,7) and (x>0).all()
   with f.with_suffix('.tmp').open('wb') as fh:np.save(fh,x)
   f.with_suffix('.tmp').replace(f);save(tag,dict(lock=sign0,sha=sha(f)))
   print(now(),f.name,x.shape,flush=True)
 summ=[]
 for name in names:
  x=np.concatenate([np.load(dest/f'{i}-{name}.npy') for i in range(3)])
  for k,stage in enumerate(['kf','paid_center_retrieval','head','aperture','total']):
   ms=x[:,k]/1e6
   summ.append(dict(path=name,stage=stage,n=len(x),mean_ms=ms.mean(),p50_ms=np.median(ms),p95_ms=np.percentile(ms,95),p99_ms=np.percentile(ms,99)))
 table(dest.parent/'components.csv',summ)
 print(now(),'DONE',len(names)*15282,flush=True)
if __name__=='__main__':
 with threadpool_limits(limits=1):main()
