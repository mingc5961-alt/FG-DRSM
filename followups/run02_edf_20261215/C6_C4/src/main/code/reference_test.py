from v2_common import *
from heads import weights_for
from simulation import summary
from dispatch import scores
def one(mode):
 s=9614000;g='R16'
 w=world_for(g,s);memo=[];cache={}
 spec=read(OUT/'historic/spec.json')
 arows=rows(PLAN/'matrix.csv')
 for arm in ['F','K','DQ','CQR']:
  c=next(r for r in arows if r['panel']==g and r['block']=='B1_MAIN' and r['arm']==arm and r['mode']==mode)
  ref=next(x for x in spec['tasks'] if x['panel']==g and x['method']==arm and x['cluster_key']==str(s) and x['mode']==('OPEN' if mode=='OPEN' else 'CLOSED'))
  r=config(c,{arm+'.32x32':np.percentile(lat(arm),95)});r['world']=w
  if mode=='OPEN':r.update(memo=memo,lifetimes=cache)
  a,ev,_=simulate(c,s,r,spec['choices'][arm])
  old=[json.loads(x) for x in gzip.open(OUT/'historic'/spec['version']/(ref['task_id']+'.gz'))]
  ev=json.loads(encode(ev))
  diff=Counter(k for x,y in zip(old,ev) for k in x if x[k]!=y[k]);assert not diff,diff
  if mode=='OPEN':
   sc=scores(dict(cell=dict(c,block='TUNE'),v='test',factor='RAW_ONCE',unit=s),ev,a)
   assert len(sc)==9
  print(arm,mode,'OK',len(ev),flush=True)
if __name__=='__main__':
 wf=worldfile('R16',9614000)
 if not wf.exists():wf.symlink_to(OUT/'historic/world_cache'/wf.name)
 p.warm()
 with ProcessPoolExecutor(2) as pool:list(pool.map(one,['OPEN','EDF']))
