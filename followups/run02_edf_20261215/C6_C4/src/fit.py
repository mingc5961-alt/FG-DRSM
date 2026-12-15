from service import *
import limits,zstandard
from multiprocessing import get_context
from types import FunctionType
def fitjob(arm,i,mode='EDF'):
 g=['R16','M8'][i%2];s=9623000+i//2
 return dict(task_id=f'FIT_{arm}_{s}_{g}_{mode}',arm=arm,seed=s,mode=mode,panel=g,seconds=.21 if mode=='EDF' else 0.,factor=.8 if mode=='EDF' else 'RAW_ONCE',split='FIT',version='fit')
def benchmark_job(j):
 a,e,_=group([j])[0]
 return dict(arm=j['arm'],key=j['task_id'],pss=v.pss(),bytes=len(zstandard.ZstdCompressor(3).compress(v.encode(e)))+len(v.encode(a)),summary=v.digest(a))
def smoke(arm):
 out=AUD/f'smoke_{arm}.json'
 if out.exists():return
 jobs=[fitjob(arm,i) for i in range(2)]
 def blocked(*a,**kw):raise AssertionError('online retrieval')
 v.p.m.legacy.old_bank=v.p.rc.public_bank=v.p.m.legacy.source.query=v.p.rc.external_packet=blocked
 resident(arm)
 start=time.monotonic()
 solo=[group([j],True)[0] for j in jobs]
 times=[time.monotonic()-start];checks=[]
 for order in [[0,1],[1,0]]:
  start=time.monotonic()
  batch=group([jobs[i] for i in order],True)
  times.append(time.monotonic()-start)
  for i,(b,be,bc) in zip(order,batch):
   a,e,c=solo[i]
   z=dict(order=order,task=jobs[i]['task_id'],max_center_abs_m=float(abs(c-bc).max()),same_plan=bool(np.array_equal(c,bc)),
          same_ledger=v.digest(a['users'])==v.digest(b['users']),mbps_diff=a['mbps']-b['mbps'],same_events=v.digest(e)==v.digest(be),
          same_failures=[x['d']>x['L']+1e-8 for x in e[:803]]==[x['d']>x['L']+1e-8 for x in be[:803]],
          same_summary=v.digest(a)==v.digest(b),**{k:a[k]==b[k] for k in ('uid_hash','prefix_hash','hold_hash','events','effective','centers')})
   checks.append(z)
   print(arm,'batch',z)
 # Exercise unmodified run02 loop with only its Head bound to the isolated service.
 orig=FunctionType(simulation.run.__code__,dict(vars(simulation),Head=lambda r,s,t:Service(arm,s),reset_bank=lambda:None),argdefs=simulation.run.__defaults__)
 j=fitjob(arm,0,'OPEN')
 a,e,_=group([j])[0]
 ref,ev,_=orig(dict(config(j),bank='NATIVE'),j['seed'],1.)
 assert v.digest(e)==v.digest(ev)
 assert all(v.digest(a[k])==v.digest(val) for k,val in ref.items())
 assert len(evaluate(j,a,e))==9
 assert [x['uid'] for x in e]==[i%16 for i in range(849)]
 assert solo[0][0]['uid_hash']!=a['uid_hash']
 # Delay exceeds some gaps in this stress check.
 assert solo[0][0]['overlap']>0
 v.save(out,dict(arm=arm,seconds=times,checks=checks,batch_equivalent=all(x['same_events'] and x['same_summary'] and x['same_plan'] for x in checks),open_equal=True,threads=limits.threads(),pss=v.pss(),jobs=jobs,version=v.sha(B/'src/service.py')))
def work(conn,core):
 os.sched_setaffinity(0,{core})
 try:
  limits.threads()
  conn.send('ready')
  j=conn.recv()
  a=benchmark_job(j)
  conn.send(a)
  conn.recv()
 except BaseException:
  import traceback
  traceback.print_exc()
  raise
def speed(arm,n):
 f=AUD/f'speed_{arm}_{n}.json'
 if f.exists():return
 assert n<=limits.allowed(),limits.resource()
 cs=limits.cores(n)
 ctx=get_context('fork')
 ps=[]
 for core in cs:
  a,b=ctx.Pipe();p=ctx.Process(target=work,args=(b,core));p.start();b.close()
  ps.append((a,p))
 try:
  for a,p in ps:assert a.recv()=='ready'
  start=time.monotonic()
  for i,(a,p) in enumerate(ps):a.send(fitjob(arm,i+2))
  results=[a.recv() for a,p in ps]
  dt=time.monotonic()-start
  r=dict(arm=arm,n=n,cores=cs,seconds=dt,hour=3600*n/dt,workers=results,parent_pss=v.pss(),peak_worker_pss=max(x['pss'] for x in results),resources=limits.resource(),version=v.sha(B/'src/service.py'))
  v.save(f,r)
  print('FIT',arm,n,'workers',r['hour'],'per hour',r['peak_worker_pss'],'PSS',r['resources']['free'],'disk')
 finally:
  for a,p in ps:
   try:a.send('exit')
   except (OSError,EOFError):pass
   p.join()
if __name__=='__main__':
 for arm in ('C4','C6'):
  resident(arm)
  if 'smoke' in sys.argv:smoke(arm)
  if 'speed' in sys.argv:
   for n in [4,6,8]:speed(arm,n)
