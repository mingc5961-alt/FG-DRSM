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
def smoke_worker(c,core,k,jobs,arm):
 os.sched_setaffinity(0,{core})
 limits.threads()
 tic=time.monotonic()
 if k<2:
  trial=group([jobs[k]],True)[0]
  j=fitjob(arm,0,'OPEN')
  if k==0:opened=group([j])[0][:2]
  else:
   orig=FunctionType(simulation.run.__code__,dict(vars(simulation),Head=lambda r,s,t:Service(arm,s),reset_bank=lambda:None),argdefs=simulation.run.__defaults__)
   opened=orig(dict(config(j),bank='NATIVE'),j['seed'],1.)[:2]
 else:
  trial=group(jobs if k==2 else jobs[::-1],True)
  opened=None
 c.send((trial,opened,time.monotonic()-tic,v.pss()))
 c.close()
def smoke_trials(jobs,arm):
 ctx=get_context('fork');out=[]
 while not limits.allowed():time.sleep(20)
 n=min(4,limits.allowed())
 for start in range(0,4,n):
  while limits.allowed()<min(4-start,n):time.sleep(20)
  work=[]
  for k,core in enumerate(limits.cores(min(n,4-start)),start):
   a,b=ctx.Pipe(False)
   p=ctx.Process(target=smoke_worker,args=(b,core,k,jobs,arm))
   p.start();b.close()
   work.append((p,a))
  for p,a in work:
   out.append(a.recv());a.close();p.join();assert p.exitcode==0
 assert len(out)==4
 return out
def smoke(arm):
 out=AUD/f'smoke_{arm}.json'
 if out.exists():return
 jobs=[fitjob(arm,i) for i in range(2)]
 def blocked(*a,**kw):raise AssertionError('online retrieval')
 v.p.m.legacy.old_bank=v.p.rc.public_bank=v.p.m.legacy.source.query=v.p.rc.external_packet=blocked
 resident(arm)
 print('4 independent FIT probes',v.now())
 trials=smoke_trials(jobs,arm)
 solo=[t[0] for t in trials[:2]]
 times=[t[2] for t in trials];checks=[]
 for order,trial in zip([[0,1],[1,0]],trials[2:],strict=True):
  batch=trial[0]
  for i,(b,be,bc) in zip(order,batch):
   a,e,c=solo[i]
   z=dict(order=order,task=jobs[i]['task_id'],max_center_abs_m=float(abs(c-bc).max()),same_plan=bool(np.array_equal(c,bc)),
          same_ledger=v.digest(a['users'])==v.digest(b['users']),mbps_diff=a['mbps']-b['mbps'],same_events=v.digest(e)==v.digest(be),
          same_failures=[x['d']>x['L']+1e-8 for x in e[:803]]==[x['d']>x['L']+1e-8 for x in be[:803]],
          same_summary=v.digest(a)==v.digest(b),**{k:a[k]==b[k] for k in ('uid_hash','prefix_hash','hold_hash','events','effective','centers')})
   checks.append(z)
   print(arm,'batch',z)
 # Exercise unmodified run02 loop with only its Head bound to the isolated service.
 j=fitjob(arm,0,'OPEN')
 a,e=trials[0][1];ref,ev=trials[1][1]
 assert v.digest(e)==v.digest(ev)
 assert all(v.digest(a[k])==v.digest(val) for k,val in ref.items())
 assert len(evaluate(j,a,e))==9
 assert [x['uid'] for x in e]==[i%16 for i in range(849)]
 assert solo[0][0]['uid_hash']!=a['uid_hash']
 # Delay exceeds some gaps in this stress check.
 assert solo[0][0]['overlap']>0
 v.save(out,dict(arm=arm,seconds=times,checks=checks,batch_equivalent=all(x['same_events'] and x['same_summary'] and x['same_plan'] for x in checks),open_equal=True,worker_pss=[t[3] for t in trials],threads=limits.threads(),pss=v.pss(),jobs=jobs,version=v.sha(B/'src/service.py')))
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
 for arm in ('C7',):
  resident(arm)
  if 'speed' in sys.argv:
   for n in [4,6,8]:
    while limits.allowed()<n:time.sleep(20)
    speed(arm,n)
  if 'smoke' in sys.argv:smoke(arm)
