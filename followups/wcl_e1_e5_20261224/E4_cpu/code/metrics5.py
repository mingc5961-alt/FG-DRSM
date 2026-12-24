from e5base import *
import pandas as pd
from functools import lru_cache
cfg=read('config/design.json')
keys=['split','panel','budget','mode','arm','alpha']
def save(name,d):
 p=Path('results/'+name+'.csv');t=p.with_suffix('.tmp')
 pd.DataFrame(d).to_csv(t,index=False);t.replace(p)
def load(stage):
 x=pd.DataFrame(r for p in sorted(Path('cache/'+stage).glob('*.json')) for r in receipt(p))
 assert not x.duplicated(keys+['seed']+(['unit'] if stage=='flight' else [])).any()
 if stage=='flight':
  assert len(x)==199*245 and x.original.sum()==1393
  for g,n,days in [('AMOV',9050,17),('IDF',4706,8)]:
   y=x[x.panel==g];assert y.seed.nunique()==days and y.groupby(['arm','alpha']).N.sum().eq(n).all()
  x=x.drop(columns='unit').groupby(keys+['seed'],as_index=False).agg({k:('first' if k in ['delay_ms','original'] else 'sum') for k in x if k not in keys+['seed','unit']})
 else:
  n=cfg['seeds'][x.split.iloc[0]][1]
  assert x.groupby(keys).size().eq(n).all()
  if stage in ('open','edf'):assert len(x)==44800
 return x.sort_values(keys+['seed'])
@lru_cache(None)
def weights(n):
 idx=np.random.default_rng(20261220).integers(0,n,(10000,n))
 return np.vstack([np.ones(n),[np.bincount(i,minlength=n) for i in idx]])
def interval(x):
 x=np.asarray(x);ok=np.isfinite(x[1:]);r=dict(value=x[0],valid=ok.mean(),uncertain=True,lo=np.nan,hi=np.nan,upper=np.nan)
 if not np.isfinite(x[0]) or ok.mean()<.95 or np.ptp(x[1:][ok])<1e-13:return r
 a,b,c=np.quantile(x[1:][ok],[.975,.025,.05])
 return dict(r,lo=2*x[0]-a,hi=2*x[0]-b,upper=2*x[0]-c,uncertain=False)
def calc(y,boot=True):
 w=weights(len(y)) if boot else np.ones((1,len(y)))
 def ratio(k,d=None,m=1):
  den=w@y[d].to_numpy(float) if d else w.sum(1)
  return np.divide(m*(w@y[k].to_numpy(float)),den,out=np.full(len(w),np.nan),where=den>0)
 z=dict(R=ratio('events','N',100),T_s=ratio('T','N'),delay_ms=ratio('delay_ms'))
 for k in ['D','L','O','U','zero']:
  if k in y:z[k+'_s' if k!='zero' else 'zero_pct']=ratio(k,'N',100 if k=='zero' else 1)
 if y['mode'].iloc[0]!='OPEN':
  for k in ['loaded','full','exclusive','exclusive_full']:
   if k in y:z['G_'+k]=ratio(k,'duration',1e-6)
  for k in ['minimum','p5','jain']:
   if k in y:z[k]=ratio(k)
  if 'permitted' in y:
   for prefix,perm,act,mis,bad,i in [('shared_','permitted','active','missed','bad','1'),('exclusive_','solo_tx','tx0','lost0','solo_lost','0')]:
    if perm in y:
     for k,a,b in [('permit',perm,'duration'),('tx',act,'duration'),('mis_tx',mis,act),('mis_permit',bad,perm),('BLER_tx','bl'+i,act),('BLER_full','bf'+i,perm)]:
      z[prefix+k+'_pct']=ratio(a,b,100)
 return z
def summary(x,boot=True):
 rows=[]
 for k,y in x.groupby(keys):
  r=dict(zip(keys,k),units=len(y),boundary_hit=k[-1] in (.1,1.8))
  if 'original' in y:r['original']=bool(y.original.iloc[0])
  for name,u in calc(y,boot).items():
   r[name]=u[0]
   if boot and name in ('R','T_s','G_loaded','G_full','G_exclusive','G_exclusive_full'):
    r.update({name+'_'+a:b for a,b in interval(u).items() if a!='value'})
  rows.append(r)
 return pd.DataFrame(rows)
if __name__=='__main__':
 x=load('flight');s=summary(x)
 save('flight_shared_frontier',s)
 save('flight_exclusive_frontier',s[[k for k in s if 'shared_' not in k and not k.startswith(('G_loaded','G_full'))]])
 save('flight_fullbuffer_frontier',s[[k for k in s if not k.startswith('G_') or 'full' in k]])
 print(len(s))
