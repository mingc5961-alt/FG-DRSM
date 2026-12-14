#!/usr/bin/env python3
"""Start an isolated follow-up study with the archived B1 deployment settings."""
import argparse,sys,os,json,hashlib,csv,re,math,fcntl,itertools
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
if 'OUT' not in os.environ:raise SystemExit('First source the restored env file.')
D=Path(os.environ['OUT'])
sys.path.insert(0,str(D/'code'))
import v2_common as v
import zstandard
from simulation import reset_bank
from heads import weights_for
WORLD=D/'code/world_cache'
BASE=v.sha(D/'final_lock.json')
if BASE!='38f04e3a93e7671862476dd16151d6736890b9d58fdb4e56b38ca65c1aed5143':raise SystemExit('Different baseline lock.')
cells={c['cell']:c for c in v.rows(D/'locked_plan/matrix.csv') if c['block']=='B1_MAIN'}
choices=v.read(D/'choices.json')
clocks={r['path']:float(r['P95'])/1000 for r in v.rows(D/'latency.csv')}
def world_input(g,seed):
 filename=f'physical-v1-{seed}-{g}.npz'
 if not fresh:
  wf=WORLD/filename
  if not wf.is_file() or v.sha(wf)!=v.read(wf.with_suffix('.json'))['sha']:raise RuntimeError('Missing or invalid world: '+str(wf))
  return wf,v.world(g,seed)
 # Relocate only the generator's private cache. Never create inputs in the frozen checkout.
 from types import FunctionType
 make=FunctionType(v.world_for.__code__,dict(v.world_for.__globals__,__file__=str(folder/'engine.py')))
 wf=folder/'world_cache'/filename
 wf.parent.mkdir(exist_ok=True)
 with wf.with_suffix('.lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  rec=wf.with_suffix('.json')
  if rec.exists():
   if not wf.is_file() or v.sha(wf)!=v.read(rec)['sha']:raise RuntimeError('Changed exploratory world: '+filename)
  elif wf.exists():raise RuntimeError('Unverified world after interruption: '+filename+'. Move it aside to regenerate.')
  w=make(g,seed)
  if not rec.exists():v.save(rec,dict(sha=v.sha(wf),seed=seed,panel=g,physical=v.stress.physical_hash(w),groups=w.groups))
  return wf,w
def execute(job):
 cell,seed=job
 c=dict(cells[cell],budget=str(budget));arm=c['arm'];g=c['panel'];key=cell+'_'+str(seed)
 v.space()
 wf,w=world_input(g,seed)
 world_sha=v.sha(wf)
 marker=folder/(key+'.json');stream=folder/(key+'.zst')
 if marker.exists():
  prev=v.read(marker)
  if prev['version']!=version or prev.get('world_sha')!=world_sha:raise RuntimeError('Run name already used for different inputs.')
  if stream.is_file() and v.sha(stream)==prev['event_sha'] and prev['checksum']==v.digest({k:x for k,x in prev.items() if k!='checksum'}):return prev['result']
 r=v.config(c,clocks);reset_bank()
 r['world']=w
 factor=float(choices[c['scale_key']]['scale'])
 a,e,_=v.simulate(c,str(seed),r,factor,False)
 result=dict(cell=cell,budget=budget,seed=seed,panel=g,mode=c['mode'],arm=arm,scale=factor,**{k:a[k] for k in ['centers','prefix_hash','events','issued','eligible','effective','mbps']})
 v.write(stream,zstandard.ZstdCompressor(level=3).compress(v.encode(e)))
 obj=dict(version=version,world_sha=world_sha,event_sha=v.sha(stream),summary=a,result=result)
 obj['checksum']=v.digest(obj)
 v.save(marker,obj)
 return result
def main():
 global folder,version,budget,fresh
 arg=argparse.ArgumentParser(description=__doc__)
 arg.add_argument('--smoke',action='store_true')
 arg.add_argument('--name')
 arg.add_argument('--cells',nargs='+',choices=sorted(cells))
 selector=arg.add_mutually_exclusive_group()
 selector.add_argument('--seeds',type=int,nargs='+',help='Reuse TEST world IDs 9624000..9624191.')
 selector.add_argument('--fresh-seeds',type=int,nargs='+',help='Exploratory worlds above 9624191. Stored only in this follow-up.')
 arg.add_argument('--budget',type=int,default=849,help='Localization quota per 180 s. Keep the frozen 849 scales.')
 arg.add_argument('--workers',type=int,default=1,choices=range(1,17))
 a=arg.parse_args()
 budget=a.budget
 fresh=a.fresh_seeds is not None
 if fresh:a.seeds=a.fresh_seeds
 if not 16<=budget<=180000000//3100:arg.error('Out of physical range.')
 if a.smoke and (budget!=849 or a.seeds or a.cells or a.name):arg.error('Smoke uses fixed inputs.')
 if a.smoke:
  a.name='restore_check';a.cells=['R0065','R0066'];a.seeds=[9624000]
 elif not a.name or not a.cells or not a.seeds or a.name=='restore_check':arg.error('Supply an independent --name, --cells and --seeds.')
 if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}',a.name):arg.error('Invalid name.')
 if fresh:
  if not all(9624191<x<2**31 for x in a.seeds):arg.error('Choose new IDs 9624192..2147483647.')
 elif not set(a.seeds)<=set(v.DESIGN['seeds']['TEST']):arg.error('Use existing TEST seeds 9624000 through 9624191.')
 jobs=list(itertools.product(a.cells,a.seeds))
 if len(set(jobs))!=len(jobs):arg.error('Repeated key.')
 for k in ('timing','tune','check','final'):
  for f,h in v.read(D/(k+'_lock.json'))['files'].items():
   if v.sha(v.R/f)!=h:raise RuntimeError('Changed frozen file '+f)
 folder=v.R/'followups'/a.name
 if folder.is_symlink() or (v.R/'followups').is_symlink():raise RuntimeError('Use a regular follow-up directory.')
 folder.mkdir(exist_ok=True,parents=True)
 guard=open(folder/'.lock','a');fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
 meta=dict(baseline=BASE,budget=budget,entry=v.sha(Path(__file__)),cells=a.cells,seeds=a.seeds,classification=('new worlds' if fresh else 'paired replay')+' / exploratory only',python=sys.version)
 version=v.digest(meta)
 if (folder/'inputs.json').exists() and v.digest(v.read(folder/'inputs.json'))!=version:raise RuntimeError('Use a different name.')
 v.save(folder/'inputs.json',meta)
 v.p.warm()
 if a.smoke:
  for s in ('EL','0','L','E'):weights_for(s)
 if a.workers==1:results=list(map(execute,jobs))
 else:
  import multiprocessing
  with ProcessPoolExecutor(a.workers,mp_context=multiprocessing.get_context('fork')) as pool:results=list(pool.map(execute,jobs))
 if a.smoke:
  with (D/'evaluation.csv').open() as fp:
   refs={x['task_id']:x for x in csv.DictReader(fp) if x['task_id'] in ('R0065_9624000','R0066_9624000')}
  for r in results:
   ref=refs[r['cell']+'_9624000']
   for k in ('prefix_hash','centers','events','eligible','issued'):
    if str(r[k])!=ref[k]:raise ValueError(k)
   for k in ('effective','mbps'):
    if not math.isclose(r[k],float(ref[k]),abs_tol=1e-6,rel_tol=0):raise ValueError(k)
  print('Frozen F OPEN / EDF matched. EL, 0, L and E models loaded.')
 v.table(folder/'summary.csv',results);print('Saved',len(results),'in',folder)
if __name__=='__main__':main()
