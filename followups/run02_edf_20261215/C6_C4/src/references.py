"""Match the original B1 EDF references using receipts, SHA, world mapping, evaluation and frozen clocks."""
import v2_common as v
from pathlib import Path
import os,math
M=Path(os.environ['OLD'])
R=v.R/'audit'
def collect():
 cells={x['cell']:x for x in v.rows(v.PLAN/'plan/references.csv')}
 original={x['cell']:x for x in v.rows(v.LOCK/'matrix.csv')}
 assert len(cells)==10 and all(x==original[k] and x['mode']=='EDF' and x['clock']=='NEW_P95' and x['budget']=='849' and x['block']=='B1_MAIN' for k,x in cells.items())
 rows=[x for x in v.rows(v.OUT/'evaluation.csv') if x['cell'] in cells]
 assert len(rows)==len(set(x['task_id'] for x in rows))==1920
 sums={k[2:]:h for h,k in (s.split('  ',1) for s in (M/'SHA256SUMS').read_text().splitlines())}
 clocks={x['path']:float(x['P95'])/1000 for x in v.rows(v.OUT/'latency.csv')}
 choices=v.read(v.OUT/'choices.json')
 version=v.sha(v.OUT/'final_lock.json')
 worlds=v.read(R/'worlds.json')
 data=[]
 for x in rows:
  k=x['task_id'];c=cells[x['cell']];seed=int(x['seed']);g=x['panel']
  assert x['version']==version and x['status']=='OK' and 9624000<=seed<=9624191 and k==x['cell']+'_'+str(seed)
  for key in ('arm','method','mode','panel','block','budget','clock','aperture','bank','shift','split'):assert x[key]==c[key],key
  file=M/'shards'/version/x['cell']/(k+'.json')
  h=v.sha(file)
  assert sums[str(file.relative_to(M))]==h
  r=v.read(file);t=r['task'];a=r['summary']
  assert r['checksum']==v.digest({kk:xx for kk,xx in r.items() if kk!='checksum'}) and r['signature']==v.digest(t)
  assert sums[str(file.with_suffix('.zst').relative_to(M))]==r['event_sha']==v.sha(file.with_suffix('.zst'))
  assert t['v']==version and t['cell']==c and t['id']==k and int(t['unit'])==seed==a['seed']
  assert t['world']==worlds[v.worldfile(g,seed).name]['sha']
  key=x['arm']+'.32x32'
  assert t['clocks']=={key:clocks[key]} and abs(a['delay_s']-clocks[key])<1e-12
  assert float(t['factor'])==float(choices[c['scale_key']]['scale'])==float(x['scale'])
  assert a['eligible']==a['issued']==803 and a['opportunities']==849
  for z in ('events','issued','eligible','effective','mbps','delay_s'):assert abs(float(x[z])-a[z])<1e-9
  assert math.isclose(min(u['bits'] for u in a['users'])/180e6,float(x['min_user']),abs_tol=1e-9)
  data.append({z:x[z] for z in ('task_id','arm','panel','seed','version','scale','clock','budget','events','issued','eligible','effective','mbps','min_user','delay_s','prefix_hash','centers')}|dict(pss=r['pss'],world=t['world'],event_sha=r['event_sha'],receipt_sha=h))
 v.table(R/'references.csv',data)
 print('matched',len(data),'world, receipt, events, evaluation, clock, scale')
if __name__=='__main__':collect()
