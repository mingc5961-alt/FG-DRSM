import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'code'))
from dispatch import *
from pipeline import check_results
def verify(t):
 assert valid(t),t['id']
 v=t['v'];k=t['id'];c=t['cell']
 meta=read(paths(v,k)[0]);a=meta['summary'];e=events(v,k)
 assert a['opportunities']==len(e)
 assert a['centers']==digest([x['center'] for x in e])
 assert a['prefix_hash']==digest([x.get('input_sha',x.get('prefix')) for x in e])
 full=[x for x in e if 'L' in x]
 assert len(full)==a['issued']==a['eligible'] and len(e)-len(full)==a['censored']
 assert sum(x['d']>x['L']+1e-8 for x in full)==a['events']
 assert abs(sum(min(x['d'],x['L']) for x in full)-a['effective'])<1e-6
 if c['mode']!='TRACE_BOTH':
  assert all((x['t']<=170)==('L' in x) for x in e)
  if c['budget']=='849':assert (len(full),len(e))==(803,849)
  if c['mode']!='OPEN':
   assert len(a['users'])==16 and sum(x['fixes'] for x in a['users'])==len(e)
   assert abs(sum(a[z] for z in 'sensing_s switch_s recovery_data_s no_plan_s empty_s active_s'.split())-180)<=1e-6
   assert abs(sum(x['bits'] for x in a['users'])/180e6-a['mbps'])<=1e-6
 elif c['mode']=='TRACE_BOTH':
  assert a['day']==t['unit'] and abs(a['mbps']-a['bits']/a['duration']/1e6)<=1e-6
 if 'native' in t:
  native=events(v,t['native']);assert [(x['t'],x['uid']) for x in native]==[(x['t'],x['uid']) for x in e]
 assert scores(t,e,a)==meta['scores']
 if c['block'] in ('TUNE','CHECK'):return None
 u=np.array([x['bits']/180e6 for x in a.get('users',[])])
 extra=dict(min_user=u.min(),p5=np.percentile(u,5),jain=u.sum()**2/(len(u)*(u@u)) if u.sum() else 0.,failed_bits=sum(x['failed_bits'] for x in a['users'])) if len(u) else {}
 for key in ('donors','local','bias_used'):
  extra['nonzero_'+key]=sum(bool(x.get(key)) for x in e)
 for key in ('dw','lw'):extra['positive_'+key]=sum(any(x.get(key,())) for x in e)
 for key in sorted(set(x['branch'] for x in e)):extra['center_'+key]=sum(x['branch']==key for x in e)
 extra.update(random_fixes=sum(x.get('random',0) for x in e),random_eligible=sum(x.get('random',0) for x in full))
 return dict(version=v,task_id=k,status='OK',unit=t['unit'],scale=t['factor'],**c,**{x:y for x,y in a.items() if x not in ('users','flights')},**extra)
def validate():
 manifest=read(OUT/'dispatched.json');v=manifest['version'];assert sha(OUT/'final_lock.json')==v
 for lock in ['final_lock','check_lock','tune_lock','timing_lock']:
  for path,h in read(OUT/(lock+'.json'))['files'].items():assert sha(R/path)==h,path
 fixed=rows(LOCK/'jobs.csv.gz');pool=rows(LOCK/'edf_pool.csv.gz')
 allt=manifest['eval']+manifest['check']+manifest['tune']
 ids={t['id'] for t in allt};assert len(ids)==len(allt)
 gates=sorted((OUT/'gate').glob('[0-9]*'))
 last=read(gates[-1]/'selection.json')
 assert last['ready'] and last['pruned_edf']+last['executed_edf']==43776
 req=[r['task_id'] for d in gates for r in rows(d/'next_edf.csv')]
 assert len(set(req))==len(req)==last['executed_edf'] and set(req)<={r['task_id'] for r in pool}
 assert {r['task_id'] for r in fixed}|set(req)==ids
 assert len(ids)==45060+len(req) and len(manifest['eval'])==30468
 assert read(LOCK/'conditional.json')['n_extra']==0
 assert len(rows(OUT/'tune_scores.csv'))+len(rows(OUT/'check.csv'))==53504+len(req)
 assert len(rows(OUT/'eligibility.csv'))==38
 groups=rows(OUT/'check_groups.csv')
 for x in rows(OUT/'eligibility.csv'):
  z=[r for r in groups if r['scale_key']==x['scale_key']]
  assert len(z)==4 and int(x['check_ok'])==int(all(int(r['passed']) for r in z))
  assert int(x['tune_ok'])==last['choices'][x['scale_key']]['selected']['tune_ok']
 evaluation=[]
 with ProcessPoolExecutor(workers()) as ex:
  for i,z in enumerate(ex.map(verify,allt,chunksize=4)):
   if z:evaluation.append(z)
   if i%1000==999:print('verified',i+1,flush=True)
 common=defaultdict(set)
 for row in evaluation:
  if row['mode']=='OPEN' and row['block'] in ('B1_MAIN','B2_TREE'):
   common[row['panel'],row['unit']].add((row['prefix_hash'],row['centers']))
 assert len(common)==384 and all(len(x)==1 for x in common.values())
 blocks=Counter(x['block'][:2] for x in evaluation)
 assert blocks==dict(R0=3072,B1=8064,B2=6336,B3=2880,B4=9216,B5=900)
 save(OUT/'accepted.json',dict(version=v,utc=now(),blocks=blocks,total=len(ids),missing=0,invalid=0,duplicates=0,pruned=last['pruned_edf'],k=len(req)//128,conditional=0))
 table(OUT/'evaluation.csv',evaluation)
 for label,field in [('aircraft','users'),('flights','flights')]:
  with gzip.open(OUT/f'per_{label}.jsonl.gz','wb') as f:
   for t in manifest['eval']:
    for x in read(paths(v,t['id'])[0])['summary'].get(field,[]):f.write(encode(dict(x,task_id=t['id']))+b'\n')
 os.chdir(OUT)
 subprocess.run([sys.executable,'-B',str(PLAN/'claims.py'),str(LOCK),'evaluation.csv','eligibility.csv','--out','inference'],check=True)
 subprocess.run([sys.executable,'-B',str(PLAN/'tree_effects.py'),str(LOCK),'evaluation.csv','eligibility.csv','tree_effects.csv'],check=True)
 assert len(rows(OUT/'tree_effects.csv'))==120 and len(rows(OUT/'inference/joint.csv'))==12
if __name__=='__main__':
 validate()
 from report import report
 report()
