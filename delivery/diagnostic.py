import os, json, zstandard, pandas as pd,numpy as np
from pathlib import Path
from collections import defaultdict,Counter
from concurrent.futures import ProcessPoolExecutor
out=Path(os.environ['OUT'])
root=out/'shards'/json.load(open(out/'accepted.json'))['version']
m=pd.read_csv(out/'locked_plan/matrix.csv',keep_default_na=False)
def collect(row):
 c=row['cell'];b=row['block'];arm=row['arm'];z=zstandard.ZstdDecompressor()
 stats=defaultdict(Counter); fail=[]
 paths=list(sorted((root/c).glob('*.zst')))
 assert len(paths)==int(row['n'])
 for path in paths:
  items=json.loads(z.decompress(path.read_bytes()))
  first=None;prev={}
  for e in items:
   if b=='B1_MAIN' and arm=='Q': groups=['all']+([] if e['fallback'] else ['used'])
   elif b=='B5_FLIGHT':groups=['lap1' if e['lap']==1 else 'revisit']
   elif b=='B4_FORK':groups=['turn' if e['t']%20>=10 else 'straight']
   elif b=='B3_WIDTH':groups=['x'.join(map(str,e['pair']))]
   elif b=='B4_SPAN':groups=['all']
   else:groups=['all','cold' if e['span']==None else ('local' if e['local'] else 'no_local')]
   for g in groups:
    a=stats[g];a['n']+=1
    a['donor_n']+=e['donors'];a['local_n']+=e['local'];a['donor_avail']+=e['donors']>0
    a['local_avail']+=e['local']>0;a['external_center']+=e['branch']=='external'
    a['donor_other_center']+=sum(e['dw'])>0 and e['branch']!='external'
    a['paired']+=e['paired'];a['single']+=e['single']
    a['bias']+=abs(e['bias_used'])>1e-12
    if arm=='Q':
     a['ne']+=e['ne'];a['fallback']+=int(e['fallback']);a['minimum']+=e['minimum']
     a['candidates']+=len(e['weights']);a['cap']+=e['capped']
    if b=='B3_WIDTH':
     u=e['uid'];a['switch']+=u in prev and prev[u]!=g;prev[u]=g
    if 'L' in e:
     t=e['d']>e['L']+1e-8
     a['eligible']+=1;a['miss']+=t;a['T']+=min(e['d'],e['L']);a['L']+=e['L'];a['d']+=e['d']
     if b=='B4_FORK' and t and first==None:first=e['t']+e['L']+.02
     if b=='B4_FORK' and t:first=min(first,e['t']+e['L']+.02)
  if b=='B4_FORK':fail.append(dict(cell=c,task=path.stem,first_failure_s=first))
 data=[]
 for g,a in stats.items():
  rec={k:row[k] for k in ['cell','block','panel','bank','mode','arm','cadence','budget','n']}
  rec.update(group=g,total=a['n'],eligible=a['eligible'],misses=a['miss'],risk_pct=100*a['miss']/max(a['eligible'],1),T=a['T']/max(a['eligible'],1),L=a['L']/max(a['eligible'],1),d=a['d']/max(a['eligible'],1))
  for k in set(a)-set(['n','eligible','miss','T','L','d']):rec[k]=a[k]/a['n']
  if arm=='Q':rec['cap_frac']=a['cap']/a['candidates']
  data.append(rec)
 return data,fail
if __name__=='__main__':
 q=m[(m.block.isin(['B5_FLIGHT','B4_FORK','B4_SPAN']))|((m.block=='B3_WIDTH')&(m.aperture=='ADAPT'))|((m.block=='B1_MAIN')&(m.arm.isin(['Q','F']))&(m['mode']!='RR'))|((m.block=='B2_MASK')&m.arm.isin(['BIAS0','HINT0']))]
 with ProcessPoolExecutor(10) as pool:rows=list(pool.map(collect,q.to_dict('records')))
 for i,name in enumerate(['event_diagnostics','fork_first']):
  data=pd.DataFrame([a for r in rows for a in r[i]])
  data.reindex(sorted(data.columns),axis=1).to_csv(name+'.csv',index=False)
  print(name,len(data))
