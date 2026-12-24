from e5base import *
import sys,functools,itertools
from types import FunctionType
phase,arm=sys.argv[1:3]
base=Path(os.environ['E5']);cfg=read('config/design.json')
deep=arm.endswith('-81')
sys.path.insert(0,os.environ['SRC'] if deep else os.environ['OUT']+'/code')
if deep:
 import run03_service as nn
 v=nn.v
else:import v2_common as v
clocks={r['path']:float(r['P95'])/1000 for r in v.rows(v.OUT/'latency.csv')}
@functools.lru_cache(1)
def world(g,s):
 if s<9760000:
  p=v.worldfile(g,s);assert sha(p)==read(p.with_suffix('.json'))['sha']
  return v.world(g,s)
 root=base/'cache/engine'
 p=root/'world_cache'/f'physical-v1-{s}-{g}.npz'
 assert p.exists() and sha(p)==read(p.with_suffix('.json'))['sha']
 fn=FunctionType(v.world_for.__code__,dict(v.world_for.__globals__,__file__=str(root/'engine.py')))
 w=fn(g,s);assert v.stress.physical_hash(w)==read(p.with_suffix('.json'))['physical']
 return w
def simulate(g,s,b,mode,k,split):
 w=world(g,s)
 c=dict(panel=g,arm=arm,mode=mode,budget=str(b),aperture='32x32',bank='NATIVE',block='B1_MAIN',shift='NONE')
 if deep:
  sec=nn.CLOCKS[arm[:2]] if mode=='EDF' else 0.
  r=nn.config(arm,g,split,mode,sec,w);r['budget']=str(b)
  send=nn.bind(v.simulate,run=nn.bind(nn.simulation.run,Head=nn.factory(arm),reset_bank=lambda:None))
 else:
  r=v.config(c,clocks);r.update(world=w,diagnostics=True)
  send=v.simulate
 a,e,_=send(c,s,r,k)
 n=cfg['slots'][str(b)]['n']
 assert n==a['issued']==a['eligible'] and len(e)==b and all(('L' in x)==(i<n) for i,x in enumerate(e))
 if deep:assert nn.Guard.hits==0
 raw=np.array([x['raw'] for x in e]);l=np.array([x['L'] for x in e[:n]])
 assert np.isfinite(raw).all() and np.isfinite(l).all()
 np.testing.assert_array_equal(issue(raw,k),[x['d'] for x in e])
 return a,raw[:n],l
def job(t):
 g,s,b,mode,ks,split=t
 key=f'cache/{arm}/{phase}/{g}-{s}-{b}-{mode}'+('' if mode=='OPEN' else '-'+str(ks[0]))+'.json'
 if Path(key+'.sha').exists():receipt(key);return 1
 k=1. if mode=='OPEN' else ks[0]
 a,raw,l=simulate(g,s,b,mode,k,split)
 if phase=='smoke':
  if deep:
   z=next(x for x in v.rows(nn.N/'results/test_index.csv') if x['panel']==g and x['arm']==arm and x['mode']==mode and int(x['seed'])==s)
  else:
   z=next(x for x in v.rows(v.OUT/'evaluation.csv') if x['block']=='B1_MAIN' and x['panel']==g and x['arm']==arm and x['mode']==mode and int(x['unit'])==s)
  assert float(z['scale'])==k and int(z['events'])==a['events']
  np.testing.assert_allclose([a['effective'],a['mbps']],[float(z['effective']),float(z['mbps'])],rtol=0,atol=1e-6)
 rows=[]
 for alpha,d in zip(ks,issue(raw,np.array(ks)[:,None])):
  row=dict(split=split,panel=g,seed=s,budget=b,mode=mode,arm=arm,alpha=alpha,delay_ms=a['delay_s']*1000,**measures(d,l))
  if alpha==k:assert row['events']==a['events'] and abs(row['T']-a['effective'])<1e-7
  if mode=='EDF':row.update(duration=180,loaded=a['mbps']*180e6,full=a['capacity_mbps']*180e6)
  rows.append(row)
 receipt(key,rows);return 0
if __name__=='__main__':
 jobs=[]
 if phase=='smoke':jobs=[('R16',9624000,849,'EDF',[cfg['fixed'][arm]],'TEST')]
 else:
  split='TUNE' if phase in ['open','edf'] else phase
  first,n=cfg['seeds'][split]
  if phase!='open':plan=read(f'config/{arm}-{phase}.json')
  for b in cfg['budgets']:
   if not deep and b in (433,849):continue
   ks=grid if phase=='open' else plan[str(b)]
   if not ks:continue
   for s,g in itertools.product(range(first,first+n),['R16','M8']):
    if phase!='edf':jobs.append((g,s,b,'OPEN',ks,split))
    if phase!='open':
     for k in ks:jobs.append((g,s,b,'EDF',[k],split))
 print(arm,phase,len(jobs),flush=True)
 if jobs:
  if not deep:v.p.warm()
  work(job,jobs,min(len(jobs),int(os.getenv('E4_WORKERS','16' if deep else '20'))))
