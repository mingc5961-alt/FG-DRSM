"""Independent model services. Only (uid, paid observation) reach each stateful head."""
from networks import *
from collections import defaultdict
import simbody,simulation,heads
from functools import lru_cache
worlds=v.read(AUD/'worlds.json')
design=v.read(v.PLAN/'plan/design.json')
@lru_cache(2)
def resident(arm):
 model=load(arm)
 c=v.read(paths[arm].parent/'inner.json')
 assert c['weight_sha256']==v.sha(paths[arm]) and c['n']==432
 return model,c['levels']['0.05']
class Service(DeepService):
 def __init__(self,arm,scale):
  assert arm in ('C6','C4')
  self.arm=arm
  self.device='cpu'
  self.model,self.q=resident(arm)
  self.scale=scale
  self.heads=defaultdict(v.p.core.OnlineTrack)
  self.hist=defaultdict(lambda:([],[]))
  self.extra={}
 def finish(self,q):
  self.extra={'raw':q.hold}
  q.hold=heads.duration(q.hold,self.scale)
  return q
 def buy(self,uid,o):
  return self.finish(super().buy(uid,o))
 def append(self,u,o):
  ts,pos=self.hist[u]
  ts.append(o.t);pos.append(o.position)
  return gm.encode(ts[-16:],pos[-16:])
def buys(requests):
 if len(requests)==1:
  svc,u,o=requests[0]
  return [svc.buy(u,o)]
 first=requests[0][0]
 assert len(set(id(r[0]) for r in requests))==len(requests)
 assert all(s.model is first.model and s.arm==first.arm for s,_,_ in requests)
 plans=gm.infer(first.model,first.arm,[s.append(u,o) for s,u,o in requests],'cpu')
 return [s.finish(s.issue([u],[o],plan[None])[0]) for (s,u,o),plan in zip(requests,plans,strict=True)]
def world(g,seed):
 f=v.worldfile(g,seed);x=worlds[f.name]
 assert f.is_symlink() and str(f.resolve())==x['source'] and v.sha(f)==x['sha']
 w=v.world_for(g,seed)
 if 'world' in x:assert v.stress.physical_hash(w)==x['world'] and list(w.groups)==x['groups']
 return w
def config(job):
 arm=job['arm'];seed=job['seed'];mode=job['mode'];g=job['panel']
 assert arm in ('C4','C6') and mode in ('OPEN','EDF') and g in ('R16','M8')
 assert seed in design['seeds'][job['split']] and (job['split']!='TEST' or mode=='EDF')
 raw=job['factor']=='RAW_ONCE'
 assert not raw or (job['split'] in ('FIT','TUNE') and mode=='OPEN')
 scale=1. if raw else float(job['factor'])
 assert scale in design['grid']
 sec=job['seconds']
 assert (mode=='OPEN' and sec==0) or (mode=='EDF' and sec>0)
 return dict(arm=arm,method=arm,bank='NO_RETRIEVAL',variant='BASE',block=job['split'],panel=g,budget='849',
             mode='OPEN' if mode=='OPEN' else 'CLOSED',schedule=mode,delay='NA' if mode=='OPEN' else 'NEW_P95',
             seconds=sec,aperture='32x32',amc='ARCHIVE',pilot='ARCHIVE',shift='NONE',load_mbps='650',
             world=world(g,seed),service=Service(arm,scale))
def overlap(sec,t):
 dt=np.diff(t)
 return dict(intervals=len(dt),over_next_start=int(np.count_nonzero(sec+v.p.closed.COST>dt+1e-12)),
             overlap=int(np.count_nonzero(sec>dt+1e-12)),overlap_s=float(np.maximum(0.,sec-dt).sum()),min_gap_s=float(dt.min()))
def group(jobs,capture=False):
 assert len({j['task_id'] for j in jobs})==len(jobs)
 gens=[simbody.simulate(dict(j,budget='849'),j['seed'],config(j),j['factor']) for j in jobs]
 req=[next(g) for g in gens];results=[];allplans=[[] for _ in gens]
 for tick in range(849):
  answers=buys(req)
  req=[]
  for i,(q,gen) in enumerate(zip(answers,gens,strict=True)):
   if capture:allplans[i].append(q.center)
   try:req.append(gen.send(q))
   except StopIteration as stop:
    assert tick==848
    a,ev,_=stop.value
    a.update(overlap(jobs[i]['seconds'],[x['t'] for x in ev]))
    a.update(uid_hash=v.digest([x['uid'] for x in ev]),hold_hash=v.digest([x['d'] for x in ev]))
    if 'users' in a:a['min_user']=min(x['bits'] for x in a['users'])/180e6
    assert len(ev)==849 and sum('L' in x for x in ev)==803 and a['censored']==46 and a['returned']==849
    results.append((a,ev,np.stack(allplans[i]) if capture else None))
 assert len(results)==len(jobs)
 return results
def evaluate(job,a,e):
 scales=design['grid'] if job['factor']=='RAW_ONCE' else [float(job['factor'])]
 rows=[]
 for scale in scales:
  r=a
  if job['mode']=='OPEN':
   y=np.array([x['L'] for x in e if 'L' in x])
   d=np.array([heads.duration(x['raw'],scale) for x in e if 'L' in x])
   r=simulation.summary(y,d,len(y))
   if job['factor']!='RAW_ONCE':assert r['events']==a['events'] and r['effective']==a['effective']
  rows.append(dict(scale_key=job['arm']+'.849.32x32',scale=scale,panel=job['panel'],seed=job['seed'],mode=job['mode'],
                   **{k:r[k] for k in ('events','issued','eligible','effective')},version=job['version'],status='OK'))
 return rows
