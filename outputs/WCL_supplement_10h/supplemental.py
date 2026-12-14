import os,sys
from pathlib import Path
S=Path(__file__).parent.resolve();main=Path(os.environ['OUT'])
sys.path.insert(0,str(main/'code'))
import dispatch as executor
from v2_common import *
primary=sha(OUT/'final_lock.json')
matrix=rows(S/'matrix.csv')
original=rows(LOCK/'matrix.csv')
source={(c['panel'],c['arm']):c['cell'] for c in original if c['block']=='B1_MAIN' and c['mode']=='EDF'}
choices=read(OUT/'choices.json')
clocks={r['path']:float(r['P95'])/1000 for r in rows(OUT/'latency.csv')}
def subpaths(v,k):
 if k.startswith('R'):folder=OUT/'shards'/primary
 else:folder=S/'shards'/v
 d=folder/k.split('_')[0]
 return d/(k+'.json'),d/(k+'.zst'),d/(k+'.npz')
def subconfig(c,delay):
 if c['mode'] in ('REPLAY_SL','REPLAY_SE'):
  assert c['arm']=='F' and c['block']=='X_CROSS'
  # Identical native F implementation, with a fixed schedule supplied by the paid controller.
  r=config(dict(c,mode='EDF'),delay)
  return dict(r,schedule=c['mode'])
 return config(c,delay)
# Process-local routing. The immutable primary program is never written to.
executor.OUT=S;executor.paths=subpaths;executor.config=subconfig
def version():
 f=S/'run_lock.json'
 inputs=[S/'registration.json',S/'supplemental.py',S/'extra_stats.py',*D.glob('*.py')]
 record=dict(inputs=sign(inputs),registration=sha(S/'registration.json'),worlds=sha(OUT/'worlds_TEST.json'),primary=primary)
 if f.exists():
  assert read(f)['lock']==record
 else:save(f,dict(utc=now(),lock=record))
 return sha(f)
def validate_plan():
 reg=read(S/'registration.json')
 assert all(sha(Path(k))==h for k,h in reg['files'].items())
 assert len(DESIGN['seeds']['TEST'])==192 and DESIGN['seeds']['TEST'][:48]==DESIGN['seeds']['NEST']
 for f,h in read(OUT/'final_lock.json')['files'].items():assert sha(R/f)==h,f
 for c in matrix:subconfig(c,clocks)
 for c in matrix:
  if c['physical']!=c['cell']:
   other=next(x for x in matrix if x['cell']==c['physical'])
   assert other['physical']==other['cell']
   assert all(c[k]==other[k] for k in ['split','arm','method','mode','budget','bank','clock','aperture','cadence','panel','shift'])
   assert choices[c['scale_key']]['scale']==choices[other['scale_key']]['scale']
def keys(c):
 return DESIGN['seeds']['TEST'][48 if c['split']=='TAIL144' else 0:]
def tasks(v):
 result=[]
 for c in matrix:
  if c['physical']!=c['cell']:continue
  factor=choices[c['scale_key']]['scale']
  for seed in keys(c):
   job=executor.make(dict(task_id=c['cell']+'_'+str(seed),unit=str(seed)),c,v,clocks,factor)
   if c['mode'].startswith('REPLAY'):
    pred=source[c['panel'],c['mode'].split('_')[1]]+'_'+str(seed)
    f,e,_=subpaths(primary,pred)
    h=read(f)['event_sha'];assert sha(e)==h
    job.update(native=pred,input_sha=h)
   result.append(job)
 assert len(result)==len(set(t['id'] for t in result))==62592
 return result
def main_extra():
 validate_plan()
 assert read(OUT/'accepted.json')['version']==primary
 v=version();print('version',v,now(),flush=True)
 values=tasks(v);p.warm();reset_bank()
 executor.phase('SUPPLEMENT',values)
 save(S/'run_complete.json',dict(utc=now(),v=v,n=len(values)))
if __name__=='__main__':main_extra()
