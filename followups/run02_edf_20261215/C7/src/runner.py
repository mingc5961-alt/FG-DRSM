"""Atomic per-job publication into the private experiment only. Resident fork workers."""
from service import *
import limits,zstandard,traceback
from multiprocessing import get_context
from multiprocessing.connection import wait
from collections import deque,Counter
def snapshot_file(label,data):
 f=RES/(label+'.json')
 if f.exists():
  if v.digest(v.read(f))!=v.digest(data):raise RuntimeError(f'Lock differs: {f}')
 else:v.save(f,data)
 return v.sha(f)
def prelock():
 assets=[B/'env',B/'guard',AUD/'packages.txt',AUD/'baseline.json',AUD/'worlds.json',AUD/'v6_sources.json',AUD/'links.json',AUD/'prefixes.csv',AUD/'development_inputs.json',AUD/'references.csv',AUD/'anchor.json',
  *v.D.glob('*.py'),*v.PLAN.glob('*.py'),*v.PLAN.glob('SHA256SUMS'),*(v.PLAN/'plan').glob('*'),*M.rglob('*.json'),*paths.values(),RES/'benchmark/inputs.json']
 assets+=[AUD/f for f in ['preregister.md','training.sha256','provenance.json','symlinks.json','public_check.json','adapter_check.json']]
 assets+=[B/'src'/(f+'.py') for f in ('derive','inputs','adapter_check','clock_audit','public_status','diagnostic')]
 assets+=[B/'src'/(f+'.py') for f in ('networks','simbody','service','adapt','limits','fit','runner','clocks','transfer_watch','protocol','supplement_report')]
 for arm in ['C7',]:
  assets.extend([AUD/f'smoke_{arm}.json',*[AUD/f'speed_{arm}_{n}.json' for n in (4,6,8)]])
 for name,h in v.read(AUD/'v6_sources.json').items():assert v.sha(v.ROOT/name)==h,name
 for line in (v.PLAN/'SHA256SUMS').read_text().splitlines():
  h,k=line.split('  ');assert v.sha(v.PLAN/k)==h,k
 assert design['default_test_n']==192 and design['seeds']['NEST']==design['seeds']['TEST'][:48]
 for arm in ('C7',):
  assert v.read(AUD/f'smoke_{arm}.json')['version']==v.sha(B/'src/service.py')
  assert v.read(paths[arm].parent/'inner.json')['weight_sha256']==v.sha(paths[arm])
 signatures=v.sign(assets)
 return snapshot_file('prelock',dict(files=signatures,spec=192,batch=1,bootstrap=20261213,draws=10000,mode='CPU float32; TUNE OPEN raw once before time-independent scoring; EDF only after NEW_P95',classification='post-hoc system comparison',design=design))
def choose():
 out={}
 for arm in ('C7',):
  trial=[v.read(AUD/f'speed_{arm}_{n}.json') for n in (4,6,8)]
  assert all(x['version']==v.sha(B/'src/service.py') for x in trial)
  for t in trial[1:]:
   assert [x['summary'] for x in trial[0]['workers']]==[x['summary'] for x in t['workers'][:4]]
  # Pick the smallest tier within 10% of the highest measured throughput.
  best=max(t['hour'] for t in trial)
  z=next(t for t in trial if t['hour']>=.9*best)
  out[arm]=dict(n=z['n'],hour=z['hour'],pss=z['peak_worker_pss'],bytes=max(x['bytes'] for t in trial for x in t['workers']))
 forecast=dict(workers=out,min_h=sum(896/z['hour'] for z in out.values()),max_h=sum(1920/z['hour'] for z in out.values()),
               max_bytes=1.3*sum(1920*z['bytes'] for z in out.values()))
 v.save(AUD/'forecast.json',forecast)
 print('FIT consumption and speed',forecast,flush=True)
 return out
def job(x,version,clocks=None,scales=None):
 seed=int(x['seed']);arm=x['arm'];f=x['factor'];g=x['panel'];m=x['mode']
 assert x['cell']+'_'+str(seed)==x['task_id']
 w=worlds[v.worldfile(g,seed).name]
 assert w['split']==x['split']
 if f=='LOCKED':f=scales[arm]
 elif f!='RAW_ONCE':f=float(f)
 return dict(task_id=x['task_id'],cell=x['cell'],arm=arm,mode=m,seed=seed,split=x['split'],panel=g,factor=f,budget=849,clock='NA' if m=='OPEN' else 'NEW_P95',
  seconds=0. if m=='OPEN' else clocks[arm],world=w['sha'],physical=w['world'],version=version,batch=x.get('batch',''))
def files(j):
 p=RES/'tasks'/j['split']/j['cell']/j['task_id']
 return p.with_suffix('.json'),p.with_suffix('.zst')
def receipt(j):
 f,e=files(j)
 r=v.read(f)
 assert r['checksum']==v.digest({k:x for k,x in r.items() if k!='checksum'})
 assert r['job']==j and r['signature']==v.digest(j) and r['event_sha']==v.sha(e)
 a=r['summary']
 assert a['seed']==j['seed'] and a['issued']==a['eligible']==803 and a['opportunities']==849 and len(r['scores'])==(9 if j['factor']=='RAW_ONCE' else 1)
 return r
def valid(j):
 f,e=files(j)
 if not f.exists():return False
 try:receipt(j);return True
 except (AssertionError,KeyError,ValueError,OSError):
  # Preserve original material on checksum failure, block version collisions.
  try:old=v.read(f).get('job',{})
  except ValueError:old={}
  if old and old!=j:raise ValueError('Conflicting receipt '+j['task_id'])
  q=RES/'quarantine'/str(time.time_ns());q.mkdir(parents=True)
  for x in (f,e):
   if x.exists():
    v.write(q/x.name,x.read_bytes())
    assert v.sha(q/x.name)==v.sha(x)
    x.unlink()
  print('quarantine',j['task_id'],q)
  return False
def execute(j):
 if valid(j):return
 f,e=files(j)
 t=time.monotonic();cpu=time.process_time()
 a,ev,_=group([j])[0]
 scores=evaluate(j,a,ev)
 v.write(e,zstandard.ZstdCompressor(level=3).compress(v.encode(ev)))
 r=dict(job=j,signature=v.digest(j),summary=a,event_sha=v.sha(e),scores=scores,pss=v.pss(),cpu_s=time.process_time()-cpu,wall_s=time.monotonic()-t,utc=v.now())
 v.save(f,dict(r,checksum=v.digest(r)))
 receipt(j)
def worker(conn,core):
 os.sched_setaffinity(0,{core})
 limits.threads()
 while True:
  j=conn.recv()
  if j is None:break
  try:execute(j)
  except Exception:conn.send(traceback.format_exc())
  else:conn.send('')
def block_retrieval(*args,**kwargs):raise AssertionError('unexpected online retrieval')
def poolstart(n):
 cs=limits.cores(n);assert len(cs)==n
 ctx=get_context('fork')
 pool={}
 for core in cs:
  a,b=ctx.Pipe()
  proc=ctx.Process(target=worker,args=(b,core))
  proc.start();b.close()
  pool[a]=proc
 return pool
def poolstop(pool):
 for a,p in pool.items():
  if p.is_alive():
   try:a.send(None)
   except OSError:pass
 for a,p in pool.items():p.join();a.close()
def progress(name,**kw):
 v.save(RES/'status.json',dict(stage=name,utc=v.now(),resources=limits.resource(),**kw))
def dispatch(name,jobs,tiers):
 assert len({j['task_id'] for j in jobs})==len(jobs)>0
 pending=[j for j in jobs if not valid(j)]
 print(v.now(),name,'jobs',len(jobs),'pending',len(pending))
 if not pending:return
 v.p.m.legacy.old_bank=v.p.rc.public_bank=v.p.m.legacy.source.query=v.p.rc.external_packet=block_retrieval
 for j in pending:resident(j['arm'])
 peak=max(tiers[j['arm']]['n'] for j in pending)
 while not limits.allowed():
  progress(name,paused=True);time.sleep(30)
 pool=poolstart(min(peak,limits.allowed()))
 done=len(jobs)-len(pending)
 start=time.monotonic();faults=Counter()
 try:
  for arm in ('C7',):
   todo=deque(j for j in pending if j['arm']==arm)
   busy={};count=0;beg=time.monotonic()
   while todo or busy:
    n=min(limits.allowed(),tiers[arm]['n'],len(pool))
    for a,p in pool.items():
     if len(busy)>=n or not todo:break
     if a in busy:continue
     if not p.is_alive():raise RuntimeError(f'Worker exited {p.pid}')
     j=todo.popleft();a.send(j);busy[a]=j
    secs=time.monotonic()-beg
    progress(name,arm=arm,total=len(jobs),done=done,inflight=[x['task_id'] for x in busy.values()],workers=n,paused=not n,
       rate_per_h=3600*count/max(secs,.001),phase_elapsed_s=time.monotonic()-start,failures=dict(faults))
    if not busy:
     time.sleep(30);continue
    for a in wait(list(busy),timeout=25):
     j=busy.pop(a);msg=a.recv()
     if msg:
      key=j['task_id'];faults[key]+=1
      v.save(RES/'failures'/f'{key}-{time.time_ns()}.json',dict(utc=v.now(),job=j,error=msg))
      print('failed',key,msg)
      if faults[key]>=3:raise RuntimeError(key)
      todo.append(j)
     else:
      receipt(j);done+=1;count+=1
      if done%8==0:print(v.now(),name,arm,done,'/',len(jobs),flush=True)
 finally:poolstop(pool)
 assert done==len(jobs) and all(valid(j) for j in jobs)
 progress(name,total=len(jobs),done=done,workers=0,phase_elapsed_s=time.monotonic()-start)
