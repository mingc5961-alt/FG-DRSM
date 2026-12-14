"""Read-only reconstruction of missing diagnostics after acceptance. Never writes to the matrix."""
import os,sys
from pathlib import Path
sys.path.insert(0,os.environ['OUT']+'/code')
from dispatch import *
from engine import angles,array_gain
Z=Path(__file__).resolve().parent
stage=Z/'diag_parts';stage.mkdir(exist_ok=True)
v=sha(OUT/'final_lock.json')
def compute(k):
 space()
 f=paths(v,k)[0];m=read(f);t=m['task'];assert valid(t)
 c=t['cell'];fork=c['block']=='B4_FORK';s=int(t['unit']);g='R16' if fork else c['panel']
 rec=stage/(k+'.json');stamp=digest([sha(Path(__file__)),sha(f),v])
 if rec.is_file() and read(rec)['key']==stamp:return read(rec)['data']
 assert sha(worldfile(g,s))==t['world']
 r=config(c,t['clocks']);r.update(world=world(g,s),sample=fork)
 a,e,slots=simulate(c,s,r,t['factor'],not fork)
 old=events(v,k)
 assert a['centers']==m['summary']['centers'] and a['prefix_hash']==m['summary']['prefix_hash']
 assert abs(a['mbps']-m['summary']['mbps'])<1e-8
 assert len(e)==len(old)==849
 assert all(all(x.get(k)==y.get(k) for k in ['t','uid','d','L','branch','center','dw']) and list(x['pair'])==y['pair'] for x,y in zip(e,old))
 rows0=[]
 base=dict(task_id=k,panel=c['panel'],arm=c['arm'],bank=c['bank'],seed=s)
 if fork:
  full=[q for q in e if 'L' in q and sum(w>0 for w in q['dw'])>=2]
  W=np.array([q['dw'] for q in full]);Y=np.array([q['paths'][2] for q in full])
  step=np.array([q['d']*2 for q in full]);idx=np.floor(step).astype(int);delta=(step-idx)[:,None,None]
  x=Y[np.arange(len(Y)),:,idx,:]*(1-delta)+Y[np.arange(len(Y)),:,np.minimum(idx+1,20),:]*delta
  avg=np.einsum('ij,ijk->ik',W/W.sum(1,keepdims=True),x)
  aim=np.broadcast_to(avg[:,None,:],x.shape).copy()
  validw=W>0
  gap=np.zeros_like(W);gap[validw]=10*np.log10(1024/array_gain(angles(aim[validw]),angles(x[validw]),(32,32)))
  near=gap.max(1)<=3;err=np.array([q['d']>q['L']+1e-8 for q in full])
  rows0.append(dict(base,eligible=a['eligible'],multi=len(full),low=int(near.sum()),miss_all=a['events'],miss_multi=int(err.sum()),low_and_miss=int((near&err).sum())))
 else:
  ap=np.array([q['pair'] for q in e])[slots[:,0].astype(int)]
  for pair in [(16,16),(16,32),(32,32)]:
   z=slots[(ap==pair).all(1)];dt=z[:,2]-z[:,1]
   if not len(z):continue
   rows0.append(dict(base,aperture='%dx%d'%pair,permitted_s=dt.sum(),tx_s=z[:,3].sum(),covered_s=dt@(z[:,6]<=3),gain_db_s=dt@(10*np.log10(np.prod(pair))-z[:,6]),margin_db_s=dt@z[:,7],bits=z[:,4].sum()))
 save(rec,dict(key=stamp,data=rows0))
 return rows0
if __name__=='__main__':
 assert (Z/'components.csv').exists() and len(rows(Z/'components.csv'))==35
 p.warm()
 ks=[t['id'] for t in read(OUT/'dispatched.json')['eval'] if t['cell']['cell'] in ('R0431','R0439') or (t['cell']['block']=='B3_WIDTH' and t['cell']['mode']=='EDF' and t['cell']['aperture']=='ADAPT' and int(t['unit']) in DESIGN['seeds']['TEST'][:2])]
 assert len(ks)==104
 print(now(),'planned',len(ks),flush=True)
 data=[]
 with ProcessPoolExecutor(15) as pool:
  for i,x in enumerate(pool.map(compute,ks),1):
   data.extend(x)
   if i%8==0:print(now(),i,flush=True)
 tab=pd.DataFrame(data)
 fork=tab[tab.panel=='FORK'].dropna(axis=1,how='all')
 fork.to_csv(Z/'donor_agreement.csv',index=False)
 print(fork.groupby('bank')[['eligible','multi','low','miss_all','miss_multi','low_and_miss']].sum().to_string())
 b=tab[tab.panel!='FORK'].dropna(axis=1,how='all');b.to_csv(Z/'aperture_samples.csv',index=False)
 totals=b.groupby(['panel','arm','aperture'])[['permitted_s','covered_s','gain_db_s','margin_db_s','tx_s','bits']].sum()
 for j in ['covered_s','gain_db_s','margin_db_s']:totals[j[:-2]]=totals[j]/totals.permitted_s
 totals.to_csv(Z/'aperture_aggregate.csv')
 print(now(),'audit complete',flush=True)
