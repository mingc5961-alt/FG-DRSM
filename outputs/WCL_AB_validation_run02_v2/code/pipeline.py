from dispatch import *
from scipy.stats import norm
import math
def worlds(split):
 dest=OUT/('worlds_'+split+'.json')
 pairs=[(g,s) for s in DESIGN['seeds'][split] for g in ('R16','M8')]
 with ProcessPoolExecutor(workers()) as pool:
  items=[]
  for i,v in enumerate(pool.map(prepare,pairs)):
   items.append(v)
   if i%8==7:print(now(),split,'worlds',i+1,len(pairs),flush=True)
 if dest.exists():assert read(dest)==items
 else:save(dest,items)
def power(check):
 rng=np.random.default_rng(20261213)
 indices=rng.integers(0,64,(2000,192))
 w=np.stack([np.bincount(i,minlength=64) for i in indices])
 z=norm.ppf(1-.05/12)
 results=[]
 for g in ['R16','M8']:
  for mode in ['OPEN','EDF']:
   for alt in ['K','SL','SE']:
    def units(m):
     data=sorted([x for x in check if x['panel']==g and x['mode']==mode and x['scale_key']==m+'.849.32x32'],key=lambda x:x['seed'])
     assert len(data)==64
     return pd.DataFrame(data)
    a,b=units('F'),units(alt)
    for metric,deltas in [('risk',[0,.003,-.003]),('T' if mode=='OPEN' else 'G',[.05] if mode=='OPEN' else [5.])]:
     def calc(d):
      if metric=='G':return d.mbps.to_numpy()
      if metric=='T':return (d.effective/d.eligible).to_numpy()
      return (d.events/d.issued).to_numpy()
     v=calc(a)-calc(b);err=w@(v-v.mean())/192;se=err.std(ddof=1)
     for delta in deltas:
      margin=.003 if metric=='risk' else 0.
      wins=err+delta<margin-z*se if metric=='risk' else err+delta>z*se
      results.append(dict(panel=g,mode=mode,contrast='F-'+alt,metric=metric,delta=delta,margin=margin,empirical_se=se,mde90=se*(z+norm.ppf(.9)),power=wins.mean(),alpha=.05/12,draws=2000,seed=20261213))
 table(OUT/'power.csv',results)
def check_results(tasks):
 rng=np.random.default_rng(20261213);w=np.stack([np.bincount(t,minlength=64) for t in rng.integers(0,64,(10000,64))])
 check=[];parts=[]
 for t in tasks:
  r=read(paths(t['v'],t['id'])[0])
  check.append(dict(r['scores'][0],mbps=r['summary']['mbps']))
 assert len(check)==9728
 power(check);table(OUT/'check.csv',check)
 for key,z in pd.DataFrame(check).groupby(['scale_key','panel','mode']):
  z=z.sort_values('seed');assert len(z)==z.seed.nunique()==64
  r=z.events.sum()/z.issued.sum();boot=(w@z.events.to_numpy())/(w@z.issued.to_numpy());up=r-np.quantile(boot-r,.05)
  bad=np.ptp(boot)<1e-14 or not np.isfinite(boot).all()
  parts.append(dict(zip(['scale_key','panel','mode'],key),risk=r,upper95=up,uncertain=int(bad),passed=int(not bad and up<=.015)))
 assert len(parts)==152
 table(OUT/'check_groups.csv',parts)
 return {k:int(all(x['passed'] for x in parts if x['scale_key']==k)) for k in DESIGN['calibration_points']}
def prep():
 for name in ['design.json','matrix.csv','development.csv','tree_matrix.csv','jobs.csv.gz','edf_pool.csv.gz']:
  assert (LOCK/name).read_bytes()==((PLAN/name).read_bytes().replace(b'\r\n',b'\n') if name=='design.json' else (PLAN/name).read_bytes()),name
 assert read(OUT/'historic/comparison.json')['matched']==64 and not any(read(OUT/'historic/eventcheck.json').values())
 assert not (OUT/'seed_review.csv').stat().st_size and (OUT/'historic/verified').exists()
 assert len(rows(OUT/'latency.csv'))==36
 assert read(LOCK/'conditional.json')['n_extra']==0
 assert read(OUT/'run01_shards.json')['checked']==56222
 assert read(OUT/'smoke.json')['version']==codehash()
 assert len([k for k in read(OUT/'release_inputs.json') if k.startswith('world_cache/')])==422
 for d,rev in [(ROOT,DESIGN['history']),(R/'prev',DESIGN['archive'])]:
  assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=d,text=True).strip()==rev
def main():
 prep();p.warm()
 clocks={r['path']:float(r['P95'])/1000 for r in rows(OUT/'latency.csv')}
 cells={r['cell']:r for k in ['matrix','development'] for r in rows(LOCK/(k+'.csv'))}
 fixed=rows(LOCK/'jobs.csv.gz');pool={x['task_id']:x for x in rows(LOCK/'edf_pool.csv.gz')}
 assert len(fixed)==45060 and len(pool)==43776
 for c in cells.values():config(c,clocks)
 files=[OUT/'release_inputs.json',OUT/'run01_shards.json',OUT/'old_raw/eligibility_diff.csv',OUT/'old_raw/W0945_resolution.csv.gz',OUT/'old_raw/changes.csv',OUT/'historic/comparison.json',OUT/'historic/eventcheck.json',OUT/'analyze.py',OUT/'report.py',*D.glob('*.py'),*PLAN.glob('*.py'),*LOCK.glob('*'),*sorted((OUT/'benchmark').glob('*.npy')),OUT/'timing_lock.json',OUT/'latency.csv',OUT/'inner.json',OUT/'environment.txt',OUT/'smoke.json',OUT/'corrected_points.json',OUT/'history_scan.csv',*sorted((OUT/'old_raw').glob('*.joblib')),A/'SHA256SUMS',A/'fit/trees.joblib',ROOT/'server-files.json',A/'release-assets.json',PLAN/'SHA256SUMS',OUT/'fit_resources.json']
 worlds('TUNE')
 v=freeze('tune_lock',files+[OUT/'worlds_TUNE.json'],dict(head=DESIGN['history'],archive=DESIGN['archive'],grid=DESIGN['grid'],qgrid=DESIGN['Q_grid'],seeds=DESIGN['seeds']))
 def dev(t):
  c=cells[t['cell']];f=c['factor']
  if f=='LOCKED':f=choices[c['scale_key']]['scale']
  elif f!='RAW_ONCE':f=float(f)
  return make(t,c,v,clocks,f)
 tune=[dev(t) for t in fixed if t['kind']=='TUNE'];assert len(tune)==4864
 phase('TUNE_OPEN',tune)
 gate=OUT/'gate';gate.mkdir(exist_ok=True);round_id=0;proof=[]
 while True:
  scores=[x for t in tune for x in read(paths(v,t['id'])[0])['scores']]
  dest=gate/f'{round_id:03d}';src=OUT/'tune_scores.csv'
  table(src,scores)
  if not (dest/'selection.json').exists():
   tmp=gate/f'pending-{time.time_ns()}'
   subprocess.run([sys.executable,'-B',str(PLAN/'tune_gate.py'),str(LOCK),str(src),'--out',str(tmp)],check=True)
   shutil.copyfile(src,tmp/'scores.csv');tmp.replace(dest)
  result=read(dest/'selection.json')
  assert result['source_sha256']==sha(src)==sha(dest/'scores.csv') and result['version']==v
  proof.extend(dest.glob('*'))
  batch=[dev(pool[t['task_id']]) for t in rows(dest/'next_edf.csv')]
  if result['ready']:
   assert not batch and result['executed_edf']+result['pruned_edf']==43776
   break
  assert batch and len(batch)%128==0
  phase(f'TUNE_EDF_{round_id}',batch);tune+=batch;round_id+=1
 choices={k:z['selected'] for k,z in result['choices'].items()};assert len(choices)==38
 assert len(tune)==4864+result['executed_edf'] and len(scores)==43776+result['executed_edf']
 save(OUT/'choices.json',choices)
 worlds('CHECK')
 v=freeze('check_lock',proof+[OUT/'choices.json',OUT/'tune_lock.json',OUT/'worlds_CHECK.json'],dict(tune=v))
 chk=[dev(t) for t in fixed if t['kind']=='CHECK'];phase('CHECK',chk)
 passed=check_results(chk)
 worlds('OLD')
 v=freeze('final_lock',files+[OUT/'tune_lock.json',OUT/'check_lock.json',OUT/'check.csv',OUT/'check_groups.csv',OUT/'power.csv',OUT/'choices.json',OUT/'worlds_OLD.json'],dict(check=v,k=result['executed_edf']//128,old=sha(A/'freeze.json'),checks=passed))
 table(OUT/'eligibility.csv',[dict(version=v,scale_key=k,tune_ok=z['tune_ok'],check_ok=passed[k]) for k,z in choices.items()])
 worlds('TEST')
 native={(c['panel'],c['arm']):c['cell'] for c in cells.values() if c['block']=='B1_MAIN' and c['mode']=='EDF'}
 tasks=[]
 for block in ['R0','B1','B2','B3','B4','B5']:
  group=[]
  for t in fixed:
   if not t['kind'].startswith(block):continue
   c=cells[t['cell']];key=c['scale_key']
   factor=oldscale(c['method']) if key.startswith('OLD_CORRECTED') else choices[key]['scale']
   job=make(t,c,v,clocks,factor)
   if c['mode'].startswith('REPLAY'):
    pred=native[c['panel'],c['mode'][-1]]+'_'+t['unit']
    job.update(native=pred,input_sha=sha(paths(v,pred)[1]))
   group.append(job)
  phase(block,group);tasks+=group
 assert len(tasks)==30468 and len(tasks+chk+tune)==45060+result['executed_edf']
 save(OUT/'dispatched.json',dict(version=v,eval=tasks,check=chk,tune=tune))
if __name__=='__main__':main()
