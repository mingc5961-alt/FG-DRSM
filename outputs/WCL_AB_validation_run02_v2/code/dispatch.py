from v2_common import *
import zstandard as zstd,io
from functools import lru_cache
from simulation import summary
from concurrent.futures import wait,FIRST_COMPLETED
def paths(v,k):
 d=OUT/'shards'/v/k.split('_')[0]
 return d/(k+'.json'),d/(k+'.zst'),d/(k+'.npz')
def valid(t):
 f,e,s=paths(t['v'],t['id'])
 try:
  a=read(f)
  return a['signature']==digest(t) and a['checksum']==digest({k:x for k,x in a.items() if k!='checksum'}) and a['event_sha']==sha(e) and (not a['sample'] or a['sample']==sha(s))
 except (KeyError,ValueError,OSError):return False
def events(v,k):
 return json.loads(zstd.ZstdDecompressor().decompress(paths(v,k)[1].read_bytes()))
def shared(t):
 c=t['cell'];a=c['arm']
 if c['mode']!='OPEN':return (t['id'],)
 return (t['unit'],c['panel'],c.get('bank'),c['budget'],c.get('cadence'),c.get('shift'),a if a in ('NM','PL','PE','HINT0','GC','GH','G14','GA') else 'dual')
def scores(t,ev,a):
 c=t['cell'];mode=c['mode']
 if c['block'] not in ('TUNE','CHECK'):return []
 scales=(DESIGN['Q_grid' if c['arm']=='Q' else 'grid'] if t['factor']=='RAW_ONCE' else [t['factor']])
 result=[]
 if mode=='OPEN':
  y=np.array([x['L'] for x in ev if 'L' in x]);h=np.array([x['raw'] for x in ev if 'L' in x])
  durations=np.minimum(10,np.floor(np.maximum(h,0)[None]*np.asarray(scales)[:,None]*50+1e-8)/50)
 for j,s in enumerate(scales):
  r=summary(y,durations[j],len(y)) if mode=='OPEN' else a
  if mode=='OPEN' and t['factor']!='RAW_ONCE':assert a['events']==r['events'] and abs(a['effective']-r['effective'])<1e-8
  result.append(dict(version=t['v'],status='OK',scale_key=c['scale_key'],scale=s,panel=c['panel'],seed=t['unit'],mode=mode,**{k:r[k] for k in ['events','issued','eligible','effective']}))
 return result
def execute_group(tasks):
 space();memo=[];life={};base=None;results=[];common=None
 for t in tasks:
  if valid(t):continue
  start=time.process_time();k=t['id'];v=t['v'];f,e,s=paths(v,k)
  c=t['cell'];g=c['panel'];unit=t['unit'];r=config(c,t['clocks'])
  if c['mode']!='TRACE_BOTH':
   seed=int(unit);scene='R16' if g=='FORK' else g
   if base is None:
    wf=worldfile(scene,seed)
    assert sha(wf)==t['world']
    base=world(scene,seed)
   r['world']=base
   if c.get('split')=='OLD':r['families']=read(worldfile(scene,seed).with_suffix('.json'))['family']
   if c['mode']=='OPEN':r.update(memo=memo,lifetimes=life)
   if 'native' in t:
    assert sha(paths(v,t['native'])[1])==t['input_sha']
    r['sequence']=[(x['uid'],x['t']) for x in events(v,t['native'])]
   r['sample']=c['block']=='B1_MAIN' and seed in DESIGN['seeds']['TEST'][:2]
  factor=1. if t['factor']=='RAW_ONCE' else t['factor']
  a,ev,slots=simulate(c,unit,r,factor,r.get('sample',False))
  if c['mode']=='OPEN':
   if common is None:common=(a['centers'],a['prefix_hash'])
   assert common==(a['centers'],a['prefix_hash'])
  write(e,zstd.ZstdCompressor(level=3).compress(encode(ev)))
  if slots is not None:
   buf=io.BytesIO();np.savez_compressed(buf,segments=slots);write(s,buf.getvalue())
  meta=dict(signature=digest(t),task=t,event_sha=sha(e),sample=sha(s) if slots is not None else '',summary=a,scores=scores(t,ev,a),cpu_s=time.process_time()-start,utc=now(),pss=pss())
  save(f,dict(meta,checksum=digest(meta)))
  assert valid(t)
  results.append(k)
 return results
def phase(name,tasks):
 assert len(tasks)==len({t['id'] for t in tasks})
 pending=[t for t in tasks if not valid(t)];start=time.monotonic();prev=len(tasks)-len(pending);done=prev
 faults=Counter();n=workers()
 def status():
  dt=time.monotonic()-start;rate=(done-prev)/max(.001,dt)
  stat=dict(stage=name,utc=now(),total=len(tasks),done=done,failed=dict(faults),workers=n,pss=pss(),memory=memory(),free=shutil.disk_usage(OUT).free,per_h=3600*rate,eta_h=(len(tasks)-done)/rate/3600 if rate else None)
  save(OUT/'status.json',stat)
  print(name,done,len(tasks),now(),flush=True)
 status()
 for attempt in range(4):
  if not pending:break
  groups=defaultdict(list)
  for t in pending:groups[shared(t)].append(t)
  queue=iter(groups.values());active={}
  with ProcessPoolExecutor(n) as pool:
   while True:
    space()
    if memory()>50*2**30:n=max(1,n//2)
    while len(active)<n and memory()<52*2**30:
     group=next(queue,None)
     if group is None:break
     active[pool.submit(execute_group,group)]=group
    if not active:
     if memory()>=52*2**30:raise MemoryError('paused dispatch')
     break
    ready,_=wait(active,timeout=30,return_when=FIRST_COMPLETED)
    for future in ready:
     group=active.pop(future)
     try:done+=len(future.result())
     except Exception:
      faults[group[0]['cell']['block']]+=1
      with (OUT/'failures.log').open('a') as fp:print(now(),group[0]['id'],traceback.format_exc(),file=fp)
      if sum(faults.values())>n:raise
    status()
  pending=[t for t in pending if not valid(t)];done=len(tasks)-len(pending);n=max(1,n//2)
 if pending:raise RuntimeError(pending[0]['id'])
 status()
def make(t,c,v,clocks,factor):
 g='R16' if c['panel']=='FORK' else c['panel'];unit=t['unit']
 obj=dict(id=t['task_id'],unit=unit,cell=c,v=v,clocks={c['arm']+'.'+c['aperture']:clocks[c['arm']+'.'+c['aperture']]},factor=factor)
 if c['mode']!='TRACE_BOTH':obj['world']=read(worldfile(g,int(unit)).with_suffix('.json'))['sha']
 return obj
