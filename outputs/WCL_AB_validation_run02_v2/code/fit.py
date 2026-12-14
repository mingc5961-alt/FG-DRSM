from v2_common import *
from heads import lifetime
from revised_heads import features
FIT=OUT/'newfit'
def fitjob(k):
 g,s=k;f=FIT/f'{g}-{s}.npz';rec=f.with_suffix('.json')
 start=time.monotonic();t=time.process_time()
 info=prepare(k)
 sig=digest([fitcode,info['sha']])
 if rec.exists() and f.exists() and (v:=read(rec))['version']==sig and v['sha']==sha(f):return v
 w=world(g,s);h=Head(dict(row('F',g),arm='F'));plans=[];truth=[];X=[];group=[];hold=[]
 for j,start_t in enumerate(__import__('simulation').sensing_starts(849)):
  end=start_t+p.closed.COST
  if end>170:break
  u=j%16;o=w.observe(u,end)
  q=h.buy(u,o);tr=h.tracks[u];c=tr.result[2]
  X.append(features(c,q.center,o,*tr.kf_result)[:252])
  plans.append(q.center);truth.append(p.truth(w,u,end,np.arange(501)*.02))
  group.append(p.core.group(c));hold.append(q.hold)
 y=lifetime(np.stack(plans),np.stack(truth));assert len(y)==803
 tmp=f.with_suffix('.part')
 with tmp.open('wb') as stream:np.savez_compressed(stream,tensor=X,life=y,group=group,hold=hold)
 tmp.replace(f)
 v=dict(version=sig,sha=sha(f),pss=pss(),rss=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,elapsed=time.monotonic()-start,cpu=time.process_time()-t,scene=g,seed=s)
 save(rec,v);print('FIT',g,s,v['elapsed'],flush=True);return v
def runfit():
 global fitcode
 fitcode=digest(sign([D/x for x in ['binding.py','fit.py','heads.py','sources.py','v2_common.py','tree_sources.py']]))
 FIT.mkdir(exist_ok=True);p.warm()
 todo=[(g,s) for s in DESIGN['seeds']['FIT'] for g in ['R16','M8']]
 report=[];best=8
 for n in [8,12,14,16,None]:
  size=n or best;k=todo[:n];todo=todo[len(k):]
  meta=FIT/f'bench{n}.json'
  if n and memory()*size/8>52*2**30:raise MemoryError('insufficient headroom')
  start=time.monotonic()
  with ProcessPoolExecutor(size) as pool:res=list(pool.map(fitjob,k))
  dt=time.monotonic()-start
  if n:
   ids=digest([r['sha'] for r in res])
   if meta.exists() and read(meta)['hash']==ids:v=read(meta)
   else:
    v=dict(workers=n,hash=ids,wall=dt,cpu=sum(x['cpu'] for x in res),max_pss=max(x['pss'] for x in res),worlds_per_h=3600*n/dt,mem=memory())
    assert v['max_pss']*n<52*2**30 and v['mem']<52*2**30
    save(meta,v)
   report.append(v);best=max(report,key=lambda r:r['worlds_per_h'])['workers']
 save(OUT/'fit_resources.json',dict(workers=best,measurements=report))
 parts=[]
 for f in sorted(FIT.glob('*.npz')):
  with np.load(f) as z:parts.append([z['tensor'],z['life'],z['group'],np.full(803,int(f.stem.split('-')[1]))])
 x,y,g,seeds=map(np.concatenate,zip(*parts));assert len(y)==64*803
 a,_,s=x.reshape(-1,3,21,2,2).transpose(1,0,2,3,4)
 def radius(i,arm):
  z=a[i];w=s[i]
  if arm=='AJ':w=w+z;z=np.zeros_like(z)
  def risk(q):
   h=p.m.m4.issue_values(np.zeros((len(z),21,2)),z,w,q)
   return float((h>y[i]+1e-8).mean())
  lo,hi=.02,20.;edge=risk(hi)
  for _ in range(12):
   q=(lo+hi)/2
   if risk(q)>.05:lo=q
   else:hi=q
  return hi,edge>.05
 params={}
 for arm in ['AS','AJ']:
  qs=[];coverage=[];default=None
  for k in range(4):
   i=g==k;n=len(set(seeds[i]));short=i.sum()<200 or n<8
   if short:
    if default is None:default=radius(g>=0,arm)
    q,failed=default
   else:q,failed=radius(i,arm)
   qs.append(q);coverage.append(dict(group=k,observations=i.sum(),seeds=n,fallback=short,unattainable=failed))
  params[arm]=qs;params[arm+'_coverage']=coverage
 save(OUT/'inner.json',params)
if __name__=='__main__':runfit()
