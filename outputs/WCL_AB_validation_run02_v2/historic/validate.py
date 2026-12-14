from worlds import *
from simulation import run,lat
import csv,gzip,datetime
def now():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def save(f,r):
 tmp=f.with_suffix('.part')
 tmp.write_text(json.dumps(r,default=lambda k:k.item(),allow_nan=False,indent=1))
 tmp.replace(f)
def job(r):
 k=r['task_id'];f=dest/(k+'.json');e=dest/(k+'.gz')
 s=int(r['cluster_key']);g=r['panel'];m=r['method']
 w=D/'world_cache'/f'physical-v1-{s}-{g}.npz'
 assert sha(w)==expected[w.name]
 scale=choices[m];ref=data[k]
 assert scale==float(ref['scale'])
 if f.exists() and e.exists():
  a=json.loads(f.read_bytes())
  if a['version']==version and a['sha']==sha(e) and a['task']==r:return a['check']
 out,ev,_=run(r,s,scale,save=s==9614000)
 center=hashlib.sha256(''.join(x['center'] for x in ev).encode()).hexdigest()
 checks=dict(centers=center==ref['centers'],length=len(ev)==849 and out['issued']==out['eligible']==803 and out['censored']==46)
 for key,value in out.items():
  if key=='users':continue
  if key in ref and ref[key]!='':
   checks[key]=abs(float(ref[key])-value)<=({'mbps':1e-6,'capacity_mbps':1e-6,'tail_bits':1e-4}.get(key,1e-9))
 if r['mode']=='CLOSED':
  checks['clock']=abs(sum(out[x] for x in 'sensing_s switch_s recovery_data_s no_plan_s empty_s active_s'.split())-180)<=1e-6
  checks['bits']=abs(sum(u['bits'] for u in out['users'])/180e6-out['mbps'])<=1e-6
  checks['p95']=abs(out['delay_s']*1000-delays[m])<1e-10
 tmp=e.with_suffix('.tmp')
 with gzip.open(tmp,'wt') as stream:
  for x in ev:stream.write(json.dumps(x,default=lambda k:k.item(),allow_nan=False)+'\n')
 tmp.replace(e)
 check=dict(task_id=k,ok=bool(all(checks.values())),failed=[a for a,b in checks.items() if not b],delta_mbps=out['mbps']-float(ref['mbps']),delta_T_sum=out['effective']-float(ref['effective']))
 save(f,dict(utc=now(),version=version,task=r,scale=scale,summary=out,sha=sha(e),check=check,centers=center))
 print(k,check['ok'],check['failed'],flush=True)
 return check
if __name__=='__main__':
 paths=sorted(D.glob('*.py'))+[D/'fit/trees.joblib']+sorted((D/'latency').glob('*.npz'))
 for f in paths:
  if f.name not in ('worlds.py','validate.py'):assert sha(f)==sha(A/f.relative_to(D))
 version=hashlib.sha256(''.join(map(sha,paths+[A/'SHA256SUMS',ROOT/'server-files.json'])).encode()).hexdigest()
 dest=D/version;dest.mkdir(exist_ok=True)
 methods=['F','K','DQ','CQR']
 delays={r['method']:float(r['P95']) for r in csv.DictReader(open(A/'latency.csv')) if r['method'] in methods}
 for m in methods:assert len(lat(m))==15282 and abs(np.percentile(lat(m),95)*1000-delays[m])<1e-10
 choices={r['method']:float(r['scale']) for r in csv.DictReader(open(A/'calibration_choices.csv')) if r['domain']=='DEFAULT' and r['target']=='1.5' and r['method'] in methods}
 tasks=[r for r in csv.DictReader(open(A/'tasks.csv')) if r['method'] in methods and r['cluster_key'] in map(str,range(9614000,9614004)) and (r['block']=='OPEN' or (r['block']=='DEPLOY' and r['schedule']=='EDF'))]
 ids={r['task_id'] for r in tasks}
 assert len(tasks)==len(ids)==len({(r['method'],r['panel'],r['mode'],r['cluster_key']) for r in tasks})==64
 data={r['task_id']:r for r in csv.DictReader(gzip.open(A/'per_world.csv.gz','rt')) if r['task_id'] in ids}
 assert set(data)==ids
 save(D/'spec.json',dict(version=version,choices=choices,P95_ms=delays,tasks=tasks))
 p.warm()
 with ProcessPoolExecutor(8) as pool:results=list(pool.map(job,tasks))
 total=sum(v['ok'] for v in results)
 save(D/'comparison.json',dict(version=version,utc=now(),matched=total,results=results))
 assert total==64,total
 print('PASS 64/64')
