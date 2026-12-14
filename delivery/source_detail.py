"""Post-hoc descriptions on NEST48 only. Group by paid speed variation using the FIT 90th percentile."""
from pathlib import Path
import os,sys
sys.path.insert(0,os.environ['OUT']+'/code')
from dispatch import *
from simulation import sensing_starts
out=Path(__file__).resolve().parent
v=sha(OUT/'final_lock.json')
def velocities(g,s):
 w=world(g,s)
 t=sensing_starts(849)[:803]+p.closed.COST
 x=np.array([w.observe(i%16,z).position for i,z in enumerate(t)])[:,:2]
 speed=np.linalg.norm(x[16:]-x[:-16],axis=1)/(t[16:]-t[:-16])
 return np.r_[np.full(32,np.nan),abs(speed[16:]-speed[:-16])]
def sample(q):
 g,s,cut=q;dv=velocities(g,s)
 cids=['R0065','R0133','R0135'] if g=='R16' else ['R0081','R0147','R0149']
 base,bi,hi=[events(v,c+'_'+str(s))[:803] for c in cids]
 rec=[]
 for i,(f,b,h) in enumerate(zip(base,bi,hi)):
  assert f['input_sha']==b['input_sha']==h['input_sha'] and f['center']==b['center']
  assert (i<32)==(f['span'] is None)
  ids=Counter()
  for uid,w in zip(f['ids'],f['dw']):
   if w>0:ids[uid]+=w
  s2=sum(w*w for w in ids.values())
  d=dict(panel=g,seed=s,cold=i<32,local=bool(f['local']),rapid=dv[i]>=cut,cut_mps=cut,n=1,donor=bool(ids),external=f['branch']=='external',
      donor_used_elsewhere=bool(ids) and f['branch']!='external',unique_ids=len(ids),
      concentration=s2/sum(ids.values())**2 if s2 else np.nan,ne=sum(ids.values())**2/s2 if s2 else np.nan,
      paired=f['paired'],single=f['single'],hint_center_change=f['center']!=h['center'],
      bias_deadline_change=f['d']!=b['d'],hint_deadline_change=f['d']!=h['d'])
  for arm,e in zip(['F','BIAS0','HINT0'],[f,b,h]):
   d[arm+'_T']=min(e['L'],e['d']);d[arm+'_risk']=100*int(e['d']>e['L']+1e-8)
  rec.append(d)
 return rec
if __name__=='__main__':
 assert (out/'components.csv').exists()
 dec=[]
 for g in ['R16','M8']:
  dc=np.nanquantile(np.concatenate([velocities(g,s) for s in DESIGN['seeds']['FIT']]),.9)
  dec.extend((g,s,dc) for s in DESIGN['seeds']['NEST'])
 with ProcessPoolExecutor(6) as pool:d=pd.DataFrame([r for z in pool.map(sample,dec) for r in z])
 assert len(d)==803*96
 results=[]
 for g,q in d.groupby('panel'):
  for label,a in [('all',q),('cold',q[q.cold]),('with_local',q[q.local]),('no_local_warm',q[~q.local&~q.cold]),('rapid',q[q.rapid])]:
   vals=a.drop(columns=['seed','panel','cold','local','rapid','n']).mean().to_dict()
   results.append(dict(panel=g,group=label,n=len(a),**vals))
 pd.DataFrame(results).to_csv(out/'source_detail.csv',index=False)
 print(now(),len(d),'source checks OK')
